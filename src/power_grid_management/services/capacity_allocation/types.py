from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Literal

type CapacityBySourceMW = Mapping[str, Decimal]
type AllocationResult = dict[int, dict[str, Decimal]]
type AllocationStrategyName = Literal["partial", "all_or_nothing"]


class AllocationStatus(StrEnum):
    UNALLOCATED = "unallocated"
    PARTIALLY_ALLOCATED = "partially_allocated"
    FULLY_ALLOCATED = "fully_allocated"


@dataclass(frozen=True)
class ConsumerDemand:
    consumer_id: int
    priority: int
    requirements: CapacityBySourceMW
    allocations: CapacityBySourceMW = field(default_factory=dict)

    @property
    def outstanding_demand(self) -> dict[str, Decimal]:
        """MW per source still needed on top of what is already allocated."""
        return {
            source_id: required - self.allocations.get(source_id, Decimal(0))
            for source_id, required in self.requirements.items()
        }

    @property
    def allocation_status(self) -> AllocationStatus:
        if all(
            self.allocations.get(source_id, Decimal(0)) == required
            for source_id, required in self.requirements.items()
        ):
            return AllocationStatus.FULLY_ALLOCATED

        if any(self.allocations.values()):
            return AllocationStatus.PARTIALLY_ALLOCATED

        return AllocationStatus.UNALLOCATED


def in_priority_order(consumers: Sequence[ConsumerDemand]) -> list[ConsumerDemand]:
    """Lower priority number first; consumer ID breaks ties."""
    return sorted(consumers, key=lambda consumer: (consumer.priority, consumer.consumer_id))
