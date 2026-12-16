from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from power_grid_management.services.capacity_allocation.types import AllocationStatus


class AllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: str
    required_capacity_mw: Decimal
    allocated_capacity_mw: Decimal


class ConsumerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    priority: int
    is_active: bool
    allocation_status: AllocationStatus
    allocations: list[AllocationResponse]
