from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.engine import Engine

from power_grid_management.services.grid.service import GridService


def get_grid_service(request: Request) -> GridService:
    return cast(GridService, request.app.state.grid_service)


def get_engine(request: Request) -> Engine:
    return cast(Engine, request.app.state.engine)


GridServiceDep = Annotated[GridService, Depends(get_grid_service)]
EngineDep = Annotated[Engine, Depends(get_engine)]
