"""Console data models. All capacity values are in decimal MW."""

from decimal import Decimal

from pydantic import BaseModel


class Source(BaseModel):
    id: str
    name: str
    total_capacity_mw: Decimal
    available_capacity_mw: Decimal


class Allocation(BaseModel):
    source_id: str
    required_capacity_mw: Decimal
    allocated_capacity_mw: Decimal


class Consumer(BaseModel):
    id: int
    name: str
    priority: int
    is_active: bool
    allocation_status: str
    allocations: list[Allocation]

    @property
    def required(self) -> Decimal:
        return sum((a.required_capacity_mw for a in self.allocations), Decimal(0))

    @property
    def allocated(self) -> Decimal:
        return sum((a.allocated_capacity_mw for a in self.allocations), Decimal(0))

    @property
    def unmet(self) -> Decimal:
        return self.required - self.allocated if self.is_active else Decimal(0)


class Comparison(BaseModel):
    partial: dict[int, dict[str, Decimal]]
    all_or_nothing: dict[int, dict[str, Decimal]]


class Grid(BaseModel):
    consumers: list[Consumer]
    sources: list[Source]
    comparison: Comparison | None = None

    @property
    def available(self) -> Decimal:
        return sum((s.available_capacity_mw for s in self.sources), Decimal(0))

    @property
    def capacity(self) -> Decimal:
        return sum((s.total_capacity_mw for s in self.sources), Decimal(0))
