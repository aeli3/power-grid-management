from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
from sqlalchemy import Engine, insert, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from power_grid_management.models import PowerAllocation, PowerConsumer, PowerSource
from power_grid_management.repositories.power_sources import get_available_capacity
from power_grid_management.schemas.import_grid_data import PowerConsumersInput, PowerSourcesInput
from power_grid_management.services.import_grid_data import import_grid_data

pytestmark = pytest.mark.integration


@pytest.fixture
def sources() -> PowerSourcesInput:
    return PowerSourcesInput.model_validate(
        {
            "sources": [
                {"id": "wind", "name": "Wind", "capacity": "10.5"},
                {"id": "solar", "name": "Solar", "capacity": 7},
                {"id": "hydro", "name": "Hydro", "capacity": 20},
            ]
        }
    )


@pytest.fixture
def consumers() -> PowerConsumersInput:
    return PowerConsumersInput.model_validate(
        {
            "consumers": [
                {
                    "name": "Clinic",
                    "priority": 1,
                    "requiredPower": [
                        {"sourceId": "wind", "capacity": "4.5"},
                        {"sourceId": "solar", "capacity": 2},
                    ],
                },
                {
                    "name": "Office",
                    "priority": 2,
                    "requiredPower": [
                        {"sourceId": "wind", "capacity": 3},
                    ],
                },
            ]
        }
    )


@pytest.fixture
def grid(session: Session, sources: PowerSourcesInput, consumers: PowerConsumersInput) -> Session:
    import_grid_data(session, sources, consumers)
    session.expunge_all()
    return session


def test_import_persists_grid_relationships(grid: Session) -> None:
    assert {s.id: (s.name, s.total_capacity_mw) for s in grid.scalars(select(PowerSource))} == {
        "wind": ("Wind", Decimal("10.5")),
        "solar": ("Solar", 7),
        "hydro": ("Hydro", 20),
    }
    clinic, office = grid.scalars(select(PowerConsumer).order_by(PowerConsumer.priority))
    assert (clinic.name, clinic.priority, clinic.is_active) == ("Clinic", 1, False)
    assert (office.name, office.priority, office.is_active) == ("Office", 2, False)
    assert {a.source.id: a.required_capacity_mw for a in clinic.allocations} == {
        "wind": Decimal("4.5"),
        "solar": 2,
    }
    (allocation,) = office.allocations
    assert (allocation.source.id, allocation.required_capacity_mw) == ("wind", 3)
    assert all(a.allocated_capacity_mw == 0 for a in grid.scalars(select(PowerAllocation)))


def test_unknown_source_rejected(
    session: Session, sources: PowerSourcesInput, consumers: PowerConsumersInput
) -> None:
    consumers.consumers[0].required_power[0].source_id = "missing"
    with pytest.raises(ValueError, match="Unknown power source IDs: missing"):
        import_grid_data(session, sources, consumers)
    assert session.scalar(select(PowerSource)) is None


def test_repeated_import_rejected(
    grid: Session, sources: PowerSourcesInput, consumers: PowerConsumersInput
) -> None:
    with pytest.raises(ValueError, match="Grid already contains data"):
        import_grid_data(grid, sources, consumers)


def test_failed_import_rolls_back_all_writes(
    engine: Engine, sources: PowerSourcesInput, consumers: PowerConsumersInput
) -> None:
    # Bypass input validation to force a database failure after sources have flushed.
    consumers.consumers[1].required_power[0].required_capacity_mw = Decimal(0)
    with pytest.raises(IntegrityError) as error, Session(engine) as writer, writer.begin():
        import_grid_data(writer, sources, consumers)
    assert isinstance(error.value.orig, CheckViolation)
    with Session(engine) as reader:
        for model in (PowerSource, PowerConsumer, PowerAllocation):
            assert reader.scalar(select(model)) is None


@pytest.mark.parametrize(
    ("consumer_id", "source_id", "expected"),
    [
        (-1, "wind", ForeignKeyViolation),
        (None, "missing", ForeignKeyViolation),
        (None, "wind", UniqueViolation),
    ],
    ids=["unknown-consumer", "unknown-source", "duplicate-allocation"],
)
def test_allocation_keys(
    grid: Session, consumer_id: int | None, source_id: str, expected: type[Exception]
) -> None:
    if consumer_id is None:
        consumer_id = grid.scalar(select(PowerConsumer.id).where(PowerConsumer.name == "Clinic"))
    with pytest.raises(IntegrityError) as error:
        grid.execute(
            insert(PowerAllocation).values(
                consumer_id=consumer_id, source_id=source_id, required_capacity_mw=1
            )
        )
    assert isinstance(error.value.orig, expected)


@pytest.mark.parametrize("allocated", [Decimal("-0.000001"), Decimal("2.000001")])
def test_allocation_bounds(grid: Session, allocated: Decimal) -> None:
    solar = grid.scalars(select(PowerAllocation).where(PowerAllocation.source_id == "solar")).one()
    solar.allocated_capacity_mw = allocated
    with pytest.raises(IntegrityError) as error:
        grid.flush()
    assert isinstance(error.value.orig, CheckViolation)


def test_available_capacity_subtracts_only_allocated_power(grid: Session) -> None:
    for allocation in grid.scalars(select(PowerAllocation)):
        allocation.allocated_capacity_mw = (
            Decimal("1.125") if allocation.source_id == "wind" else Decimal(2)
        )
    grid.flush()
    assert get_available_capacity(grid) == {"wind": Decimal("8.25"), "solar": 5, "hydro": 20}


def test_migration_round_trip(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", engine.url.render_as_string(hide_password=False))
    config = Config("alembic.ini")
    tables = {"power_sources", "power_consumers", "power_allocations"}
    try:
        command.downgrade(config, "base")
        assert tables.isdisjoint(inspect(engine).get_table_names())
    finally:
        command.upgrade(config, "head")
    assert tables.issubset(inspect(engine).get_table_names())
