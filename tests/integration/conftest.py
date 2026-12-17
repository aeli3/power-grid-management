from collections.abc import Generator, Iterator
from contextlib import contextmanager
from decimal import Decimal
from functools import partial

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

from power_grid_management.database import make_engine, make_session_factory
from power_grid_management.models import PowerAllocation, PowerConsumer, PowerSource
from power_grid_management.services.capacity_allocation import (
    AllocationStrategy,
    PartialAllocationStrategy,
)
from power_grid_management.services.grid.service import GridService


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with PostgresContainer(
        "postgres:17-alpine",
        driver="psycopg",
    ) as postgres:
        database_url = postgres.get_connection_url()

        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setenv("DATABASE_URL", database_url)
            command.upgrade(Config("alembic.ini"), "head")

        engine = make_engine(database_url)

        try:
            yield engine
        finally:
            engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        try:
            yield session
        finally:
            session.rollback()


@pytest.fixture
def grid_service(engine: Engine) -> Iterator[GridService]:
    with _seeded_grid(engine, PartialAllocationStrategy()) as service:
        yield service


@pytest.fixture(scope="module")
def grid_factory(engine: Engine):
    """Create a fresh grid for each generated example within a pytest invocation."""
    return partial(_seeded_grid, engine)


@contextmanager
def _seeded_grid(engine: Engine, strategy: AllocationStrategy) -> Generator[GridService]:
    session_factory = make_session_factory(engine)

    with session_factory.begin() as session:
        session.add(
            PowerSource(
                id="1",
                name="Solar Farm",
                total_capacity_mw=Decimal(150),
            )
        )

        session.flush()

        for consumer_id, name, priority, demand in [
            (1, "Hospital", 1, 100),
            (2, "Residential", 2, 80),
            (3, "Factory", 3, 150),
            (4, "School", 2, 90),
        ]:
            session.add(
                PowerConsumer(
                    id=consumer_id,
                    name=name,
                    priority=priority,
                    allocations=[
                        PowerAllocation(source_id="1", required_capacity_mw=Decimal(demand))
                    ],
                )
            )

    try:
        yield GridService(session_factory, strategy)
    finally:
        with session_factory.begin() as session:
            session.execute(delete(PowerAllocation))
            session.execute(delete(PowerConsumer))
            session.execute(delete(PowerSource))
