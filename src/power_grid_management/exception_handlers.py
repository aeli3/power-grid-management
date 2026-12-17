import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeoutError

from power_grid_management.services.grid.exceptions import ConsumerNotFoundError

logger = logging.getLogger(__name__)


def _is_temporary_database_error(exc: DBAPIError) -> bool:
    sqlstate = getattr(exc.orig, "sqlstate", None)
    # Lock unavailable, server shutdown or startup, and connection exceptions.
    return (
        exc.connection_invalidated
        or sqlstate in {"55P03", "57P01", "57P02", "57P03"}
        or (sqlstate is not None and sqlstate.startswith("08"))
        or (isinstance(exc, OperationalError) and sqlstate is None)
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ConsumerNotFoundError)
    async def handle_consumer_not_found(
        request: Request, exc: ConsumerNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DBAPIError)
    @app.exception_handler(DatabaseTimeoutError)
    async def handle_database_error(
        request: Request, exc: DBAPIError | DatabaseTimeoutError
    ) -> JSONResponse:
        logger.error("Database operation failed", exc_info=exc)
        if isinstance(exc, DatabaseTimeoutError) or _is_temporary_database_error(exc):
            return JSONResponse(
                status_code=503, content={"detail": "Database temporarily unavailable"}
            )
        return JSONResponse(status_code=500, content={"detail": "Internal database error"})
