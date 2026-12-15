from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from power_grid_management.models import PowerAllocation, PowerConsumer, PowerSource
from power_grid_management.schemas.import_grid_data import PowerConsumersInput, PowerSourcesInput


def validate_source_references(
    sources: PowerSourcesInput,
    consumers: PowerConsumersInput,
) -> None:
    source_ids = {source.id for source in sources.sources}

    unknown_ids = {
        requirement.source_id
        for consumer in consumers.consumers
        for requirement in consumer.required_power
        if requirement.source_id not in source_ids
    }

    if unknown_ids:
        raise ValueError(f"Unknown power source IDs: {', '.join(sorted(unknown_ids))}")


def import_grid_data(
    session: Session,
    sources: PowerSourcesInput,
    consumers: PowerConsumersInput,
) -> None:
    validate_source_references(sources, consumers)

    if (
        session.scalar(select(PowerSource.id).limit(1)) is not None
        or session.scalar(select(PowerConsumer.id).limit(1)) is not None
    ):
        raise ValueError("Grid already contains data")

    session.add_all(
        [
            PowerSource(
                id=source.id,
                name=source.name,
                total_capacity_mw=source.total_capacity_mw,
            )
            for source in sources.sources
        ]
    )

    session.flush()

    for consumer_data in consumers.consumers:
        consumer = PowerConsumer(
            name=consumer_data.name,
            priority=consumer_data.priority,
            is_active=False,
            allocations=[
                PowerAllocation(
                    source_id=requirement.source_id,
                    required_capacity_mw=requirement.required_capacity_mw,
                    allocated_capacity_mw=Decimal(0),
                )
                for requirement in consumer_data.required_power
            ],
        )

        session.add(consumer)

    session.flush()
