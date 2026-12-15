from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Protocol

from .types import ConsumerDemand


class AllocationStrategy(Protocol):
    def allocate(
        self,
        consumers: Sequence[ConsumerDemand],
        available_capacity: Mapping[str, Decimal],
    ) -> dict[int, dict[str, Decimal]]: ...
