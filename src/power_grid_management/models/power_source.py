from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .power_allocation import PowerAllocation


class PowerSource(Base):
    __tablename__ = "power_sources"
    __table_args__ = (CheckConstraint("total_capacity_mw > 0"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)

    total_capacity_mw: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    allocations: Mapped[list[PowerAllocation]] = relationship(
        back_populates="source",
    )
