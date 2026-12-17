from fastapi import APIRouter

from power_grid_management.dependencies import GridServiceDep
from power_grid_management.schemas.power_source import SourceResponse
from power_grid_management.services.grid.types import SourceState

router = APIRouter(
    prefix="/sources",
    tags=["Power Sources"],
)


@router.get("", response_model=list[SourceResponse])
def get_sources(service: GridServiceDep) -> list[SourceState]:
    return service.get_sources()
