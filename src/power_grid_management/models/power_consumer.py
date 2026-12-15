from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Identity, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .power_allocation import PowerAllocation


class PowerConsumer(Base):
    __tablename__ = "power_consumers"
    __table_args__ = (CheckConstraint("priority >= 1"),)

    id: Mapped[int] = mapped_column(
        Integer,
        Identity(),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(String, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=false()
    )

    allocations: Mapped[list[PowerAllocation]] = relationship(
        back_populates="consumer",
    )
