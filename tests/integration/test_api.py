from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from power_grid_management.config import Settings
from power_grid_management.main import create_app
from power_grid_management.repositories.power_sources import lock_sources
from power_grid_management.schemas.power_consumer import ConsumerResponse
from power_grid_management.services.grid.service import GridService

pytestmark = pytest.mark.integration


@pytest.fixture
def client(
    engine: Engine,
    grid_service: GridService,
) -> Iterator[TestClient]:
    settings = Settings(
        database_url=engine.url.render_as_string(hide_password=False), allocation_strategy="partial"
    )

    with TestClient(create_app(settings)) as client:
        yield client


@pytest.mark.usefixtures("grid_service")
def test_all_or_nothing_retries_waiting_consumer_on_release(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALLOCATION_STRATEGY", "all_or_nothing")
    settings = Settings(database_url=engine.url.render_as_string(hide_password=False))
    with TestClient(create_app(settings)) as client:
        hospital = "/api/v1/consumers/1/activation"
        residential = "/api/v1/consumers/2/activation"
        assert client.put(hospital).status_code == 200
        waiting = client.put(residential).json()
        assert waiting["is_active"]
        assert waiting["allocation_status"] == "unallocated"
        assert Decimal(waiting["allocations"][0]["allocated_capacity_mw"]) == 0
        assert Decimal(client.get("/api/v1/sources").json()[0]["available_capacity_mw"]) == 50

        assert client.delete(hospital).status_code == 200
        consumers = client.get("/api/v1/consumers").json()
        served = next(c for c in consumers if c["id"] == 2)
        assert served["allocation_status"] == "fully_allocated"
        assert Decimal(served["allocations"][0]["allocated_capacity_mw"]) == 80


def test_get_consumers(client: TestClient) -> None:
    response = client.get("/api/v1/consumers")

    assert response.status_code == 200
    consumers = response.json()
    assert [consumer["id"] for consumer in consumers] == [1, 2, 4, 3]
    assert all(consumer["is_active"] is False for consumer in consumers)


def test_activate_consumer(client: TestClient) -> None:
    response = client.put("/api/v1/consumers/1/activation")

    assert response.status_code == 200

    consumer = response.json()

    assert consumer["is_active"] is True
    assert consumer["allocation_status"] == "fully_allocated"
    assert Decimal(consumer["allocations"][0]["allocated_capacity_mw"]) == Decimal(100)


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_unknown_consumer(client: TestClient, method: str) -> None:
    response = client.request(method, "/api/v1/consumers/999/activation")

    assert response.status_code == 404
    assert response.json()["detail"] == "Consumer 999 not found"


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("consumer_id", ["abc", "-1", "0"])
def test_invalid_consumer_id(
    client: TestClient,
    method: str,
    consumer_id: str,
) -> None:
    response = client.request(method, f"/api/v1/consumers/{consumer_id}/activation")

    assert response.status_code == 422


@pytest.mark.parametrize("endpoint", ["/health/live", "/health/ready"])
def test_health_checks(client: TestClient, endpoint: str) -> None:
    response = client.get(endpoint)

    assert response.status_code == 200


def test_deactivation_redistributes_capacity(client: TestClient) -> None:
    assert client.put("/api/v1/consumers/1/activation").status_code == 200
    assert client.put("/api/v1/consumers/2/activation").status_code == 200

    response = client.delete("/api/v1/consumers/1/activation")

    assert response.status_code == 200
    consumer = response.json()
    assert consumer["id"] == 1
    assert consumer["is_active"] is False
    assert consumer["allocation_status"] == "unallocated"
    assert Decimal(consumer["allocations"][0]["allocated_capacity_mw"]) == 0

    consumers = {c["id"]: c for c in client.get("/api/v1/consumers").json()}
    assert ConsumerResponse.model_validate(consumers[1]) == ConsumerResponse.model_validate(
        consumer
    )
    assert consumers[2]["allocation_status"] == "fully_allocated"
    assert Decimal(consumers[2]["allocations"][0]["allocated_capacity_mw"]) == 80
    assert Decimal(client.get("/api/v1/sources").json()[0]["available_capacity_mw"]) == 70


def test_get_sources_after_activation(client: TestClient) -> None:
    assert client.put("/api/v1/consumers/1/activation").status_code == 200
    response = client.get("/api/v1/sources")

    assert response.status_code == 200
    (source,) = response.json()
    assert source["id"] == "1"
    assert source["name"] == "Solar Farm"
    assert Decimal(source["total_capacity_mw"]) == 150
    assert Decimal(source["available_capacity_mw"]) == 50


@pytest.mark.parametrize(
    ("existing_id", "status", "allocated"),
    [(1, "partially_allocated", 50), (3, "unallocated", 0)],
)
def test_activation_with_insufficient_capacity(
    client: TestClient, existing_id: int, status: str, allocated: int
) -> None:
    assert client.put(f"/api/v1/consumers/{existing_id}/activation").status_code == 200
    response = client.put("/api/v1/consumers/2/activation")

    assert response.status_code == 200
    consumer = response.json()
    assert consumer["is_active"] is True
    assert consumer["allocation_status"] == status
    (allocation,) = consumer["allocations"]
    assert Decimal(allocation["required_capacity_mw"]) == 80
    assert Decimal(allocation["allocated_capacity_mw"]) == allocated


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_repeated_activation_request_is_idempotent(client: TestClient, method: str) -> None:
    url = "/api/v1/consumers/1/activation"
    if method == "DELETE":
        assert client.put(url).status_code == 200
    assert client.put("/api/v1/consumers/2/activation").status_code == 200

    first = client.request(method, url)
    assert first.status_code == 200
    assert first.json()["is_active"] == (method == "PUT")
    consumers = client.get("/api/v1/consumers").json()
    sources = client.get("/api/v1/sources").json()

    repeated = client.request(method, url)
    assert repeated.status_code == 200
    assert ConsumerResponse.model_validate(repeated.json()) == ConsumerResponse.model_validate(
        first.json()
    )
    assert client.get("/api/v1/consumers").json() == consumers
    assert client.get("/api/v1/sources").json() == sources


def test_lock_timeout_returns_503_and_allows_retry(client: TestClient, session: Session) -> None:
    url = "/api/v1/consumers/1/activation"
    before = client.get("/api/v1/consumers").json()
    with session.begin():
        lock_sources(session)
        response = client.put(url)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database temporarily unavailable"}
    assert client.get("/api/v1/consumers").json() == before
    retry = client.put(url)
    assert retry.status_code == 200
    assert retry.json()["is_active"] is True


def test_root_redirects_to_swagger(client: TestClient) -> None:
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
    assert client.get("/docs").status_code == 200
    assert "/" not in client.get("/openapi.json").json()["paths"]


def test_bulk_activation_respects_priority_and_reset_is_idempotent(client: TestClient) -> None:
    url = "/api/v1/consumers/all/activation"
    consumers = client.put(url).json()
    assert all(c["is_active"] for c in consumers)
    assert {c["id"]: Decimal(c["allocations"][0]["allocated_capacity_mw"]) for c in consumers} == {
        1: 100,
        2: 50,
        3: 0,
        4: 0,
    }
    assert client.put(url).json() == consumers
    reset = client.delete(url).json()
    assert all(not c["is_active"] and c["allocation_status"] == "unallocated" for c in reset)
    assert client.delete(url).json() == reset
    assert Decimal(client.get("/api/v1/sources").json()[0]["available_capacity_mw"]) == 150


def test_comparison_ignores_and_preserves_reservations(client: TestClient) -> None:
    url = "/api/v1/grid/strategy-comparison"
    assert client.get(url).json() == {"partial": {}, "all_or_nothing": {}}
    client.put("/api/v1/consumers/2/activation")
    client.put("/api/v1/consumers/1/activation")
    before = client.get("/api/v1/consumers").json()
    preview = client.get(url).json()
    assert preview["partial"].keys() == preview["all_or_nothing"].keys() == {"1", "2"}
    assert Decimal(preview["partial"]["2"]["1"]) == 50
    assert preview["all_or_nothing"]["2"] == {}
    assert client.get("/api/v1/consumers").json() == before
    client.delete("/api/v1/consumers/1/activation")
    assert Decimal(client.get(url).json()["all_or_nothing"]["2"]["1"]) == 80
    activated = client.put("/api/v1/consumers/all/activation").json()
    assert next(c for c in activated if c["id"] == 2) == next(c for c in before if c["id"] == 2)
