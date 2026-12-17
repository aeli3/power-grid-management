import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import errors
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeoutError

from power_grid_management.exception_handlers import register_exception_handlers


def database_response(error: Exception):
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/")
    def fail() -> None:
        raise error

    with TestClient(app) as client:
        return client.get("/")


@pytest.mark.parametrize(
    "error",
    [
        DatabaseTimeoutError("pool exhausted"),
        OperationalError(None, None, OSError("connection refused")),
        DBAPIError(None, None, Exception(), connection_invalidated=True),
        DBAPIError(None, None, errors.AdminShutdown()),
        DBAPIError(None, None, errors.ConnectionFailure()),
    ],
    ids=["pool-timeout", "connection-refused", "invalidated", "shutdown", "connection-failure"],
)
def test_temporary_database_failure_returns_503(error: Exception) -> None:
    response = database_response(error)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database temporarily unavailable"}


def test_unexpected_database_failure_hides_query_details() -> None:
    response = database_response(DBAPIError("SELECT private_data", None, errors.UndefinedTable()))

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal database error"}
