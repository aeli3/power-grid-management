import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from power_grid_management.config import Settings
from power_grid_management.database import make_engine, make_session_factory
from power_grid_management.routers import health, power_consumers, power_sources
from power_grid_management.services.capacity_allocation.partial import PartialAllocationStrategy
from power_grid_management.services.exceptions import ConsumerNotFoundError
from power_grid_management.services.grid import GridService

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app_settings = settings or Settings()

        engine = make_engine(app_settings.database_url)
        session_factory = make_session_factory(engine)

        app.state.engine = engine
        app.state.grid_service = GridService(
            session_factory,
            PartialAllocationStrategy(),
        )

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

    app.include_router(power_consumers.router, prefix="/api/v1")
    app.include_router(power_sources.router, prefix="/api/v1")
    app.include_router(health.router)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    @app.exception_handler(ConsumerNotFoundError)
    async def handle_consumer_not_found(
        request: Request,
        exc: ConsumerNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc)},
        )

    @app.exception_handler(DBAPIError)
    async def handle_database_error(
        request: Request,
        exc: DBAPIError,
    ) -> JSONResponse:
        sqlstate = getattr(exc.orig, "sqlstate", None)

        logger.error("Database operation failed", exc_info=exc)

        if (
            exc.connection_invalidated
            or sqlstate in {"55P03", "57P01", "57P02", "57P03"}
            or (sqlstate is not None and sqlstate.startswith("08"))
            or (isinstance(exc, OperationalError) and sqlstate is None)
        ):
            return JSONResponse(
                status_code=503,
                content={"detail": "Database temporarily unavailable"},
            )

        return JSONResponse(
            status_code=500,
            content={"detail": "Internal database error"},
        )

    @app.exception_handler(TimeoutError)
    async def handle_database_timeout(
        request: Request,
        exc: TimeoutError,
    ) -> JSONResponse:
        logger.error("Database connection timed out", exc_info=exc)

        return JSONResponse(
            status_code=503,
            content={"detail": "Database temporarily unavailable"},
        )

    return app


app = create_app()
