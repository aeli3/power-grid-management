"""HTTP client for the grid API."""

import asyncio

import httpx

from .models import Comparison, Grid


class GridClient:
    def __init__(self, base_url: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self.http = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/api/v1/", timeout=12, transport=transport
        )

    async def load(self) -> Grid:
        consumers, sources = await asyncio.gather(
            self.http.get("consumers"), self.http.get("sources")
        )
        return Grid(
            consumers=consumers.raise_for_status().json(),
            sources=sources.raise_for_status().json(),
        )

    async def compare(self) -> Comparison:
        response = await self.http.get("grid/strategy-comparison")
        return Comparison.model_validate_json(response.raise_for_status().content)

    async def set_active(self, consumer_id: int | None, active: bool) -> None:
        target = "all" if consumer_id is None else str(consumer_id)
        response = await self.http.request(
            "PUT" if active else "DELETE", f"consumers/{target}/activation"
        )
        response.raise_for_status()
