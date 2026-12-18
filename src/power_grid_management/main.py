from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from power_grid_management.config import Settings
from power_grid_management.database import make_engine, make_session_factory
from power_grid_management.exception_handlers import register_exception_handlers
from power_grid_management.routers import grid, health, power_consumers, power_sources
from power_grid_management.services.capacity_allocation import (
    AllOrNothingAllocationStrategy,
    PartialAllocationStrategy,
)
from power_grid_management.services.grid.service import GridService


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app_settings = settings or Settings()

        engine = make_engine(app_settings.database_url)
        session_factory = make_session_factory(engine)

        app.state.engine = engine
        strategy = (
            AllOrNothingAllocationStrategy()
            if app_settings.allocation_strategy == "all_or_nothing"
            else PartialAllocationStrategy()
        )
        app.state.grid_service = GridService(session_factory, strategy)

        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Power Grid Management API",
        description="Priority-based power grid capacity allocation",
        version="1.0.0",
        lifespan=lifespan,
    )

    register_exception_handlers(app)
    app.include_router(grid.router, prefix="/api/v1")
    app.include_router(power_consumers.router, prefix="/api/v1")
    app.include_router(power_sources.router, prefix="/api/v1")
    app.include_router(health.router)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    return app


app = create_app()
