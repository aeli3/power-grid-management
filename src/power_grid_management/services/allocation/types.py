from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class AllocationStatus(StrEnum):
    UNALLOCATED = "unallocated"
    PARTIALLY_ALLOCATED = "partially_allocated"
    FULLY_ALLOCATED = "fully_allocated"


@dataclass(frozen=True)
class ConsumerDemand:
    consumer_id: int
    priority: int
    requirements: Mapping[str, Decimal]
    allocations: Mapping[str, Decimal] = field(default_factory=dict)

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
