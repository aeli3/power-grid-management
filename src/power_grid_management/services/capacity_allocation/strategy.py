from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from .all_or_nothing import AllOrNothingAllocationStrategy
from .partial import PartialAllocationStrategy
from .types import AllocationResult, AllocationStrategyName, CapacityBySourceMW, ConsumerDemand


class AllocationStrategy(Protocol):
    def allocate(
        self,
        consumers: Sequence[ConsumerDemand],
        available_capacity: CapacityBySourceMW,
    ) -> AllocationResult: ...


ALLOCATION_STRATEGIES: Mapping[AllocationStrategyName, Callable[[], AllocationStrategy]] = {
    "partial": PartialAllocationStrategy,
    "all_or_nothing": AllOrNothingAllocationStrategy,
}
