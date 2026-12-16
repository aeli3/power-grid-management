from fastapi import APIRouter
from sqlalchemy import text

from power_grid_management.dependencies import EngineDep

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get("/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def readiness(engine: EngineDep) -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    return {"status": "ready"}
