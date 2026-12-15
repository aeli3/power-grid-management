from copy import deepcopy
from decimal import Decimal

import pytest

from power_grid_management.services.capacity_allocation import (
    AllocationStatus,
    ConsumerDemand,
    PartialAllocationStrategy,
)


def test_allocate_partially_in_priority_order() -> None:
    consumers = [
        ConsumerDemand(
            consumer_id=1,
            priority=2,
            requirements={"1": Decimal(80)},
        ),
        ConsumerDemand(
            consumer_id=2,
            priority=1,
            requirements={"1": Decimal(100)},
        ),
    ]

    strategy = PartialAllocationStrategy()

    capacity = {"1": Decimal(150)}
    original = deepcopy((consumers, capacity))
    result = strategy.allocate(consumers, capacity)

    assert result == {
        2: {"1": Decimal(100)},
        1: {"1": Decimal(50)},
    }
    assert (consumers, capacity) == original


def test_allocate_only_outstanding_capacity() -> None:
    consumer = ConsumerDemand(
        consumer_id=1,
        priority=2,
        requirements={"1": Decimal(80)},
        allocations={"1": Decimal(50)},
    )

    strategy = PartialAllocationStrategy()

    result = strategy.allocate(
        [consumer],
        {"1": Decimal(100)},
    )

    assert result == {1: {"1": Decimal(30)}}


def test_equal_priority_gives_lower_consumer_id_first_access() -> None:
    consumers = [
        ConsumerDemand(2, 1, {"1": Decimal(10)}),
        ConsumerDemand(1, 1, {"1": Decimal(10)}),
    ]

    result = PartialAllocationStrategy().allocate(consumers, {"1": Decimal(10)})

    assert result == {1: {"1": Decimal(10)}, 2: {}}


def test_allocate_fractional_capacity_independently_per_source() -> None:
    consumers = [
        ConsumerDemand(1, 1, {"1": Decimal("0.1"), "2": Decimal(5)}),
        ConsumerDemand(2, 2, {"1": Decimal("0.3"), "2": Decimal(1)}),
    ]
    capacity = {"1": Decimal("0.3"), "2": Decimal(2)}

    result = PartialAllocationStrategy().allocate(consumers, capacity)

    assert result == {
        1: {"1": Decimal("0.1"), "2": Decimal(2)},
        2: {"1": Decimal("0.2")},
    }


def test_zero_available_capacity_returns_empty_allocation() -> None:
    consumer = ConsumerDemand(1, 1, {"1": Decimal(10)})

    result = PartialAllocationStrategy().allocate([consumer], {"1": Decimal(0)})

    assert result == {1: {}}


def test_fully_allocated_consumer_leaves_capacity_for_next_consumer() -> None:
    consumers = [
        ConsumerDemand(1, 1, {"1": Decimal(10)}, allocations={"1": Decimal(10)}),
        ConsumerDemand(2, 2, {"1": Decimal(5)}),
    ]

    result = PartialAllocationStrategy().allocate(consumers, {"1": Decimal(10)})

    assert result == {1: {}, 2: {"1": Decimal(5)}}


def test_unknown_source_raises_key_error() -> None:
    consumer = ConsumerDemand(1, 1, {"missing": Decimal(10)})

    with pytest.raises(KeyError, match="missing"):
        PartialAllocationStrategy().allocate([consumer], {"1": Decimal(10)})


def test_no_consumers_returns_no_allocations() -> None:
    assert PartialAllocationStrategy().allocate([], {"1": Decimal(10)}) == {}


@pytest.mark.parametrize(
    ("allocations", "expected"),
    [
        ({}, AllocationStatus.UNALLOCATED),
        ({"1": Decimal(50)}, AllocationStatus.PARTIALLY_ALLOCATED),
        ({"1": Decimal(100)}, AllocationStatus.PARTIALLY_ALLOCATED),
        ({"1": Decimal(100), "2": Decimal(20)}, AllocationStatus.FULLY_ALLOCATED),
    ],
)
def test_allocation_status(allocations: dict[str, Decimal], expected: AllocationStatus) -> None:
    consumer = ConsumerDemand(
        consumer_id=1,
        priority=1,
        requirements={"1": Decimal(100), "2": Decimal(20)},
        allocations=allocations,
    )

    assert consumer.allocation_status == expected
