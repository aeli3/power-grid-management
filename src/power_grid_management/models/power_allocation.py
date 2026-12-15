from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .power_consumer import PowerConsumer
    from .power_source import PowerSource


class PowerAllocation(Base):
    __tablename__ = "power_allocations"
    __table_args__ = (
        CheckConstraint("required_capacity_mw > 0"),
        CheckConstraint("allocated_capacity_mw >= 0"),
        CheckConstraint("allocated_capacity_mw <= required_capacity_mw"),
    )

    consumer_id: Mapped[int] = mapped_column(
        ForeignKey("power_consumers.id"),
        primary_key=True,
    )

    source_id: Mapped[str] = mapped_column(
        ForeignKey("power_sources.id"),
        primary_key=True,
        index=True,
    )

    required_capacity_mw: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    allocated_capacity_mw: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
        default=Decimal(0),
        server_default=text("0"),
    )

    consumer: Mapped[PowerConsumer] = relationship(
        back_populates="allocations",
    )

    source: Mapped[PowerSource] = relationship(
        back_populates="allocations",
    )
