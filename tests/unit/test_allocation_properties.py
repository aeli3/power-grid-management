from copy import deepcopy
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from power_grid_management.services.capacity_allocation import (
    AllocationStrategy,
    AllOrNothingAllocationStrategy,
    ConsumerDemand,
    PartialAllocationStrategy,
)

type Grid = tuple[list[ConsumerDemand], dict[str, Decimal]]


@st.composite
def grids(draw: st.DrawFn) -> Grid:
    """Generate exact MW values at the same six-decimal precision as PostgreSQL."""
    sources = [str(i) for i in range(draw(st.integers(1, 4)))]
    capacity = {source: draw(st.decimals(0, 100, places=6)) for source in sources}
    demand = st.decimals(Decimal("0.000001"), 100, places=6)
    consumers = []
    for consumer_id in range(1, draw(st.integers(1, 8)) + 1):
        priority = draw(st.integers(1, 3))
        required = draw(st.dictionaries(st.sampled_from(sources), demand, min_size=1))
        existing = {
            source: draw(st.decimals(0, amount, places=6)) for source, amount in required.items()
        }
        consumers.append(ConsumerDemand(consumer_id, priority, required, existing))
    return consumers, capacity


@given(grid=grids())
def test_capacity_and_demand_bounds(strategy: AllocationStrategy, grid: Grid) -> None:
    consumers, capacity = grid
    original = deepcopy(grid)
    result = strategy.allocate(consumers, capacity)

    assert grid == original
    assert result == strategy.allocate(list(reversed(consumers)), capacity)
    assert result.keys() == {c.consumer_id for c in consumers}
    for source, available in capacity.items():
        assert sum(grant.get(source, 0) for grant in result.values()) <= available
    for consumer in consumers:
        grant = result[consumer.consumer_id]
        assert grant.keys() <= consumer.requirements.keys()
        for source, amount in grant.items():
            assert 0 < amount <= consumer.requirements[source] - consumer.allocations[source]


@given(grid=grids())
def test_partial_satisfies_higher_priority_demand_first(grid: Grid) -> None:
    consumers, capacity = grid
    result = PartialAllocationStrategy().allocate(consumers, capacity)
    ordered = sorted(consumers, key=lambda c: (c.priority, c.consumer_id))
    # Each priority group, including ID tie-breaks, gets all it can use before the next.
    for source, available in capacity.items():
        outstanding = Decimal(0)
        granted = Decimal(0)
        for consumer in ordered:
            if source in consumer.requirements:
                outstanding += consumer.requirements[source] - consumer.allocations[source]
            granted += result[consumer.consumer_id].get(source, Decimal(0))
            assert granted == min(available, outstanding)


@given(grid=grids())
def test_all_or_nothing_completes_demand_or_skips_when_a_source_is_short(grid: Grid) -> None:
    consumers, capacity = grid
    result = AllOrNothingAllocationStrategy().allocate(consumers, capacity)
    remaining = capacity.copy()
    for consumer in sorted(consumers, key=lambda c: (c.priority, c.consumer_id)):
        grant = result[consumer.consumer_id]
        if grant:
            for source, required in consumer.requirements.items():
                assert consumer.allocations[source] + grant.get(source, 0) == required
            for source, amount in grant.items():
                remaining[source] -= amount
                assert remaining[source] >= 0
        else:
            assert consumer.allocations == consumer.requirements or any(
                consumer.allocations[source] + remaining[source] < required
                for source, required in consumer.requirements.items()
            )
