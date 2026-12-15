from collections.abc import Sequence
from typing import Protocol

from .types import AllocationResult, CapacityBySourceMW, ConsumerDemand


class AllocationStrategy(Protocol):
    def allocate(
        self,
        consumers: Sequence[ConsumerDemand],
        available_capacity: CapacityBySourceMW,
    ) -> AllocationResult: ...
