from collections.abc import Sequence
from decimal import Decimal

from .types import AllocationResult, CapacityBySourceMW, ConsumerDemand


class PartialAllocationStrategy:
    """Grant as much outstanding demand as each source can supply independently.

    Process consumers by ascending priority number, breaking ties by consumer ID.
    A shortage at one source leaves the consumer eligible for other sources.
    The next consumer receives what remains, up to its own outstanding demand.

    This makes use of spare capacity, but a consumer may reserve power it
    cannot use until its other requirements are met."""

    def allocate(
        self,
        consumers: Sequence[ConsumerDemand],
        available_capacity: CapacityBySourceMW,
    ) -> AllocationResult:
        """Return additional MW per consumer and source without modifying the inputs."""
        remaining = dict(available_capacity)
        result: AllocationResult = {}
        ordered_consumers = sorted(consumers, key=lambda c: (c.priority, c.consumer_id))

        for consumer in ordered_consumers:
            allocation: dict[str, Decimal] = {}

            for source_id, required in consumer.requirements.items():
                outstanding = required - consumer.allocations.get(source_id, Decimal(0))
                amount = min(outstanding, remaining[source_id])
                if amount > 0:
                    allocation[source_id] = amount
                    remaining[source_id] -= amount

            result[consumer.consumer_id] = allocation

        return result
