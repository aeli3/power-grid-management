import pytest

from power_grid_management.services.capacity_allocation import (
    AllocationStrategy,
    AllOrNothingAllocationStrategy,
    PartialAllocationStrategy,
)


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(PartialAllocationStrategy(), id="partial"),
        pytest.param(AllOrNothingAllocationStrategy(), id="all_or_nothing"),
    ],
)
def strategy(request: pytest.FixtureRequest) -> AllocationStrategy:
    return request.param
