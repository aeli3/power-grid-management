from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from power_grid_management.models import PowerAllocation, PowerSource


def get_sources(session: Session) -> list[PowerSource]:
    statement = select(PowerSource).order_by(PowerSource.id)
    return list(session.scalars(statement).all())


def get_available_capacity(session: Session) -> dict[str, Decimal]:
    statement = (
        select(
            PowerSource.id,
            PowerSource.total_capacity_mw
            - func.coalesce(func.sum(PowerAllocation.allocated_capacity_mw), 0),
        )
        .outerjoin(PowerAllocation, PowerSource.id == PowerAllocation.source_id)
        .group_by(PowerSource.id, PowerSource.total_capacity_mw)
    )
    return {source_id: capacity for source_id, capacity in session.execute(statement)}


def lock_sources(session: Session) -> None:
    """Serialize allocation changes by locking every source row in ID order.

    All writers take the same locks in the same order, so two transactions can
    never both read the same free capacity and over-allocate a source.
    """
    session.execute(text("SET LOCAL lock_timeout = '5s'"))
    statement = select(PowerSource.id).order_by(PowerSource.id).with_for_update()
    # Fetch the rows only to acquire the locks; the IDs themselves are unused.
    session.execute(statement).all()
