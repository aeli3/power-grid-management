from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from power_grid_management.models import PowerAllocation, PowerSource
from power_grid_management.services.capacity_allocation import CapacityBySourceMW


def get_sources(session: Session) -> list[PowerSource]:
    stmt = select(PowerSource).order_by(PowerSource.id)
    return list(session.scalars(stmt).all())


def get_available_capacity(session: Session) -> CapacityBySourceMW:
    stmt = (
        select(
            PowerSource.id,
            PowerSource.total_capacity_mw
            - func.coalesce(func.sum(PowerAllocation.allocated_capacity_mw), 0),
        )
        .outerjoin(PowerAllocation, PowerSource.id == PowerAllocation.source_id)
        .group_by(PowerSource.id, PowerSource.total_capacity_mw)
    )
    return {source_id: capacity for source_id, capacity in session.execute(stmt)}


def lock_sources(session: Session) -> None:
    session.execute(text("SET LOCAL lock_timeout = '5s'"))
    statement = select(PowerSource.id).order_by(PowerSource.id).with_for_update()
    session.execute(statement).all()
