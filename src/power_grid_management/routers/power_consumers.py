from typing import Annotated

from fastapi import APIRouter, Path

from power_grid_management.dependencies import GridServiceDep
from power_grid_management.schemas.power_consumer import ConsumerResponse
from power_grid_management.services.grid.types import ConsumerState

router = APIRouter(
    prefix="/consumers",
    tags=["Consumers"],
)

ConsumerId = Annotated[int, Path(gt=0)]


@router.get("", response_model=list[ConsumerResponse])
def get_consumers(service: GridServiceDep) -> list[ConsumerState]:
    return service.get_consumers()


@router.put("/all/activation", response_model=list[ConsumerResponse])
def activate_all_consumers(service: GridServiceDep) -> list[ConsumerState]:
    return service.activate_all_consumers()


@router.delete("/all/activation", response_model=list[ConsumerResponse])
def deactivate_all_consumers(service: GridServiceDep) -> list[ConsumerState]:
    return service.deactivate_all_consumers()


@router.put(
    "/{consumer_id}/activation",
    response_model=ConsumerResponse,
)
def activate_consumer(
    consumer_id: ConsumerId,
    service: GridServiceDep,
) -> ConsumerState:
    return service.activate_consumer(consumer_id)


@router.delete(
    "/{consumer_id}/activation",
    response_model=ConsumerResponse,
)
def deactivate_consumer(
    consumer_id: ConsumerId,
    service: GridServiceDep,
) -> ConsumerState:
    return service.deactivate_consumer(consumer_id)
