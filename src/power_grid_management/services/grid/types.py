from dataclasses import dataclass
from decimal import Decimal

from power_grid_management.services.capacity_allocation.types import AllocationStatus


@dataclass(frozen=True)
class AllocationState:
    source_id: str
    required_capacity_mw: Decimal
    allocated_capacity_mw: Decimal


@dataclass(frozen=True)
class ConsumerState:
    id: int
    name: str
    priority: int
    is_active: bool
    allocation_status: AllocationStatus
    allocations: tuple[AllocationState, ...]


@dataclass(frozen=True)
class SourceState:
    id: str
    name: str
    total_capacity_mw: Decimal
    available_capacity_mw: Decimal
