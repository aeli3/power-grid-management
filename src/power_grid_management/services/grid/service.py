from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from power_grid_management.models import PowerConsumer
from power_grid_management.repositories.power_consumers import get_consumer, get_consumers
from power_grid_management.repositories.power_sources import (
    get_available_capacity,
    get_sources,
    lock_sources,
)
from power_grid_management.services.capacity_allocation.strategy import AllocationStrategy
from power_grid_management.services.capacity_allocation.types import ConsumerDemand
from power_grid_management.services.grid.exceptions import ConsumerNotFoundError
from power_grid_management.services.grid.types import AllocationState, ConsumerState, SourceState


class GridService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        allocation_strategy: AllocationStrategy,
    ) -> None:
        self._session_factory = session_factory
        self._allocation_strategy = allocation_strategy

    def activate_consumer(self, consumer_id: int) -> ConsumerState:
        with self._session_factory.begin() as session:
            lock_sources(session)

            consumer = self._get_consumer_or_raise(session, consumer_id)

            if not consumer.is_active:
                consumer.is_active = True
                self.redistribute_capacity(session)

            return self._to_consumer_state(consumer)

    def deactivate_consumer(self, consumer_id: int) -> ConsumerState:
        with self._session_factory.begin() as session:
            lock_sources(session)

            consumer = self._get_consumer_or_raise(session, consumer_id)

            if consumer.is_active:
                consumer.is_active = False

                for allocation in consumer.allocations:
                    allocation.allocated_capacity_mw = Decimal(0)

                self.redistribute_capacity(session)

            return self._to_consumer_state(consumer)

    def redistribute_capacity(self, session: Session) -> None:
        session.flush()

        available_capacity = get_available_capacity(session)

        active_consumers = get_consumers(session, active_only=True)

        demands = [self._to_consumer_demand(consumer) for consumer in active_consumers]

        additional_allocations = self._allocation_strategy.allocate(demands, available_capacity)

        for consumer in active_consumers:
            allocations_by_source = {
                allocation.source_id: allocation for allocation in consumer.allocations
            }

            for source_id, capacity in additional_allocations.get(consumer.id, {}).items():
                allocations_by_source[source_id].allocated_capacity_mw += capacity

        session.flush()

    def get_consumers(self) -> list[ConsumerState]:
        with self._session_factory() as session:
            return [self._to_consumer_state(consumer) for consumer in get_consumers(session)]

    def get_sources(self) -> list[SourceState]:
        with self._session_factory() as session:
            available_capacity = get_available_capacity(session)

            return [
                SourceState(
                    id=source.id,
                    name=source.name,
                    total_capacity_mw=source.total_capacity_mw,
                    available_capacity_mw=available_capacity[source.id],
                )
                for source in get_sources(session)
            ]

    @staticmethod
    def _get_consumer_or_raise(session: Session, consumer_id: int) -> PowerConsumer:
        consumer = get_consumer(session, consumer_id)
        if consumer is None:
            raise ConsumerNotFoundError(consumer_id)
        return consumer

    @staticmethod
    def _to_consumer_demand(consumer: PowerConsumer) -> ConsumerDemand:
        return ConsumerDemand(
            consumer_id=consumer.id,
            priority=consumer.priority,
            requirements={
                allocation.source_id: allocation.required_capacity_mw
                for allocation in consumer.allocations
            },
            allocations={
                allocation.source_id: allocation.allocated_capacity_mw
                for allocation in consumer.allocations
            },
        )

    @classmethod
    def _to_consumer_state(cls, consumer: PowerConsumer) -> ConsumerState:
        demand = cls._to_consumer_demand(consumer)
        return ConsumerState(
            id=consumer.id,
            name=consumer.name,
            priority=consumer.priority,
            is_active=consumer.is_active,
            allocation_status=demand.allocation_status,
            allocations=tuple(
                AllocationState(
                    source_id=allocation.source_id,
                    required_capacity_mw=allocation.required_capacity_mw,
                    allocated_capacity_mw=allocation.allocated_capacity_mw,
                )
                for allocation in sorted(consumer.allocations, key=lambda item: item.source_id)
            ),
        )
