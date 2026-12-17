from collections.abc import Sequence
from decimal import Decimal

from .types import AllocationResult, CapacityBySourceMW, ConsumerDemand


class AllOrNothingAllocationStrategy:
    """Grant all outstanding demand across every required source or grant nothing.

    Process consumers by ascending priority number, breaking ties by consumer ID.
    If any source falls short, discard the proposed allocation and move on to
    the next consumer. Existing reservations remain unchanged.

    This suits consumers that need their full supply to operate. Capacity can
    sit idle, and smaller requests can repeatedly pass a larger waiting request."""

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

                if outstanding > remaining[source_id]:
                    allocation.clear()
                    break

                if outstanding > 0:
                    allocation[source_id] = outstanding

            # Deduct capacity only after every required source has passed the check.
            for source_id, amount in allocation.items():
                remaining[source_id] -= amount

            result[consumer.consumer_id] = allocation

        return result
