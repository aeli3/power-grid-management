from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from power_grid_management.models import PowerConsumer


def get_consumers(
    session: Session,
    *,
    active_only: bool = False,
) -> list[PowerConsumer]:
    statement = (
        select(PowerConsumer)
        .options(joinedload(PowerConsumer.allocations))
        .order_by(PowerConsumer.priority, PowerConsumer.id)
    )

    if active_only:
        statement = statement.where(PowerConsumer.is_active.is_(True))

    return list(session.scalars(statement).unique().all())


def get_consumer(
    session: Session,
    consumer_id: int,
) -> PowerConsumer | None:
    statement = (
        select(PowerConsumer)
        .where(PowerConsumer.id == consumer_id)
        .options(joinedload(PowerConsumer.allocations))
    )

    return session.scalars(statement).unique().one_or_none()
