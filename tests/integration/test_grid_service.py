from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import Mock

import pytest
from sqlalchemy import delete
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from power_grid_management.database import make_session_factory
from power_grid_management.models import PowerAllocation, PowerConsumer, PowerSource
from power_grid_management.repositories.power_sources import lock_sources
from power_grid_management.services.capacity_allocation import (
    PartialAllocationStrategy,
)
from power_grid_management.services.capacity_allocation.types import AllocationStatus
from power_grid_management.services.exceptions import ConsumerNotFoundError
from power_grid_management.services.grid import GridService

pytestmark = pytest.mark.integration


@pytest.fixture
def grid_service(engine: Engine) -> Iterator[GridService]:
    session_factory = make_session_factory(engine)

    with session_factory.begin() as session:
        session.add(
            PowerSource(
                id="1",
                name="Solar Farm",
                total_capacity_mw=Decimal(150),
            )
        )

        session.flush()

        for consumer_id, name, priority, demand in [
            (1, "Hospital", 1, 100),
            (2, "Residential", 2, 80),
            (3, "Factory", 3, 150),
            (4, "School", 2, 90),
        ]:
            session.add(
                PowerConsumer(
                    id=consumer_id,
                    name=name,
                    priority=priority,
                    allocations=[
                        PowerAllocation(source_id="1", required_capacity_mw=Decimal(demand))
                    ],
                )
            )

    try:
        yield GridService(
            session_factory,
            PartialAllocationStrategy(),
        )
    finally:
        with session_factory.begin() as session:
            session.execute(delete(PowerAllocation))
            session.execute(delete(PowerConsumer))
            session.execute(delete(PowerSource))


def test_deactivation_redistributes_capacity(
    grid_service: GridService,
) -> None:
    hospital = grid_service.activate_consumer(1)
    residential = grid_service.activate_consumer(2)

    assert hospital.allocation_status == AllocationStatus.FULLY_ALLOCATED
    assert residential.allocation_status == AllocationStatus.PARTIALLY_ALLOCATED

    grid_service.deactivate_consumer(1)

    hospital, residential, *_ = grid_service.get_consumers()

    assert hospital.is_active is False
    assert hospital.allocations[0].allocated_capacity_mw == Decimal(0)

    assert residential.is_active is True
    assert residential.allocation_status == AllocationStatus.FULLY_ALLOCATED
    assert residential.allocations[0].allocated_capacity_mw == Decimal(80)

    (source,) = grid_service.get_sources()

    assert source.available_capacity_mw == Decimal(70)


def allocated_mw(service: GridService) -> dict[int, Decimal]:
    return {c.id: c.allocations[0].allocated_capacity_mw for c in service.get_consumers()}


@pytest.mark.parametrize(
    ("existing", "status", "amount", "remaining"),
    [
        (None, AllocationStatus.FULLY_ALLOCATED, 80, 70),
        (1, AllocationStatus.PARTIALLY_ALLOCATED, 50, 0),
        (3, AllocationStatus.UNALLOCATED, 0, 0),
    ],
    ids=["full", "partial", "zero_available"],
)
def test_activation(
    grid_service: GridService,
    existing: int | None,
    status: AllocationStatus,
    amount: int,
    remaining: int,
) -> None:
    if existing is not None:
        grid_service.activate_consumer(existing)
    consumer = grid_service.activate_consumer(2)
    assert consumer.is_active
    assert consumer.allocation_status == status
    assert consumer.allocations[0].allocated_capacity_mw == amount
    assert consumer in grid_service.get_consumers()
    assert grid_service.get_sources()[0].available_capacity_mw == remaining


def test_higher_priority_activation_does_not_preempt(grid_service: GridService) -> None:
    grid_service.activate_consumer(2)
    grid_service.activate_consumer(1)
    assert allocated_mw(grid_service) == {1: 70, 2: 80, 3: 0, 4: 0}


def test_redistribution_follows_priority_then_id_across_releases(grid_service: GridService) -> None:
    for consumer_id in (3, 4, 2, 1):
        grid_service.activate_consumer(consumer_id)
    assert allocated_mw(grid_service) == {1: 0, 2: 0, 3: 150, 4: 0}

    grid_service.deactivate_consumer(3)
    assert allocated_mw(grid_service) == {1: 100, 2: 50, 3: 0, 4: 0}

    grid_service.deactivate_consumer(1)
    assert allocated_mw(grid_service) == {1: 0, 2: 80, 3: 0, 4: 70}
    assert grid_service.get_sources()[0].available_capacity_mw == 0


def test_redistribution_skips_inactive_higher_priority_consumers(grid_service: GridService) -> None:
    grid_service.activate_consumer(4)
    grid_service.activate_consumer(3)
    assert allocated_mw(grid_service) == {1: 0, 2: 0, 3: 60, 4: 90}
    grid_service.deactivate_consumer(4)
    assert allocated_mw(grid_service) == {1: 0, 2: 0, 3: 150, 4: 0}


@pytest.mark.parametrize("operation", ["activate_consumer", "deactivate_consumer"])
def test_repeated_operation_is_idempotent(grid_service: GridService, operation: str) -> None:
    grid_service.activate_consumer(1)
    if operation == "deactivate_consumer":
        grid_service.activate_consumer(2)
        grid_service.activate_consumer(3)
    change = getattr(grid_service, operation)
    first = change(2)
    before = grid_service.get_consumers()
    assert change(2) == first
    assert grid_service.get_consumers() == before


@pytest.mark.parametrize("operation", ["activate_consumer", "deactivate_consumer"])
def test_unknown_consumer(grid_service: GridService, operation: str) -> None:
    with pytest.raises(ConsumerNotFoundError) as error:
        getattr(grid_service, operation)(999)
    assert error.value.consumer_id == 999


def test_concurrent_activation_never_overallocates(grid_service: GridService) -> None:
    start = Barrier(4, timeout=10)

    def activate(consumer_id: int) -> None:
        start.wait()
        grid_service.activate_consumer(consumer_id)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(activate, [1, 2, 3, 4]))

    consumers = grid_service.get_consumers()
    assert all(c.is_active for c in consumers)
    assert sum(allocated_mw(grid_service).values()) == 150
    assert grid_service.get_sources()[0].available_capacity_mw == 0


def test_lock_timeout_rolls_back(grid_service: GridService, session: Session) -> None:
    grid_service.activate_consumer(1)
    before = grid_service.get_consumers()
    with session.begin():
        lock_sources(session)
        with pytest.raises(OperationalError) as error:
            grid_service.deactivate_consumer(1)
        assert getattr(error.value.orig, "sqlstate", None) == "55P03"

    assert grid_service.get_consumers() == before
    assert not grid_service.deactivate_consumer(1).is_active


@pytest.mark.parametrize("operation", ["activate_consumer", "deactivate_consumer"])
def test_strategy_failure_rolls_back(
    grid_service: GridService, engine: Engine, operation: str
) -> None:
    grid_service.activate_consumer(1)
    grid_service.activate_consumer(2)
    before = grid_service.get_consumers()
    strategy = Mock(spec=PartialAllocationStrategy)
    strategy.allocate.side_effect = RuntimeError("allocation failed")
    failing_service = GridService(make_session_factory(engine), strategy)

    with pytest.raises(RuntimeError, match="allocation failed"):
        getattr(failing_service, operation)(3 if operation == "activate_consumer" else 1)

    assert grid_service.get_consumers() == before
    assert grid_service.get_sources()[0].available_capacity_mw == 0


def test_released_capacity_is_redistributed_per_source(
    grid_service: GridService, session: Session
) -> None:
    with session.begin():
        session.add(PowerSource(id="2", name="Wind", total_capacity_mw=Decimal(60)))
        session.flush()
        for consumer_id, demand in [(3, 60), (1, 20), (2, 60)]:
            session.add(
                PowerAllocation(
                    consumer_id=consumer_id, source_id="2", required_capacity_mw=Decimal(demand)
                )
            )

    for consumer_id in (3, 2, 1):
        grid_service.activate_consumer(consumer_id)

    released = grid_service.deactivate_consumer(3)
    assert released.allocation_status == AllocationStatus.UNALLOCATED
    assert all(a.allocated_capacity_mw == 0 for a in released.allocations)

    hospital, residential, *_ = grid_service.get_consumers()
    assert hospital.allocation_status == AllocationStatus.FULLY_ALLOCATED
    assert residential.allocation_status == AllocationStatus.PARTIALLY_ALLOCATED
    assert [(a.source_id, a.allocated_capacity_mw) for a in hospital.allocations] == [
        ("1", Decimal(100)),
        ("2", Decimal(20)),
    ]
    assert [(a.source_id, a.allocated_capacity_mw) for a in residential.allocations] == [
        ("1", Decimal(50)),
        ("2", Decimal(40)),
    ]
    assert all(source.available_capacity_mw == 0 for source in grid_service.get_sources())
