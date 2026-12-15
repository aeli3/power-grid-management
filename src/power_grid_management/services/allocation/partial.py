from collections.abc import Mapping, Sequence
from decimal import Decimal

from .types import ConsumerDemand


class PartialAllocationStrategy:
    def allocate(
        self,
        consumers: Sequence[ConsumerDemand],
        available_capacity: Mapping[str, Decimal],
    ) -> dict[int, dict[str, Decimal]]:
        remaining_capacity = dict(available_capacity)
        new_allocations: dict[int, dict[str, Decimal]] = {}

        ordered_consumers = sorted(consumers, key=lambda c: (c.priority, c.consumer_id))

        for consumer in ordered_consumers:
            allocation: dict[str, Decimal] = {}

            for source_id, required in consumer.requirements.items():
                already_allocated = consumer.allocations.get(source_id, Decimal(0))

                outstanding = required - already_allocated

                allocated = min(
                    outstanding,
                    remaining_capacity[source_id],
                )

                if allocated > 0:
                    allocation[source_id] = allocated
                    remaining_capacity[source_id] -= allocated

            new_allocations[consumer.consumer_id] = allocation

        return new_allocations
