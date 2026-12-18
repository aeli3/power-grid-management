from fastapi import APIRouter

from power_grid_management.dependencies import GridServiceDep
from power_grid_management.services.capacity_allocation import AllocationResult

router = APIRouter(prefix="/grid", tags=["Grid"])


@router.get("/strategy-comparison")
def compare_strategies(service: GridServiceDep) -> dict[str, AllocationResult]:
    """Preview MW per active consumer and source, starting both policies from zero."""
    return service.compare_strategies()
