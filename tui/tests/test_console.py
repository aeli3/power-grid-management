import asyncio

import httpx
from grid_console.app import Console
from grid_console.client import GridClient
from grid_console.dialog import Dialog
from textual.widgets import Static


def test_empty_grid_then_navigate_and_filter() -> None:
    sources = []
    consumers = []

    def respond(request: httpx.Request) -> httpx.Response:
        data = consumers if request.url.path.endswith("/consumers") else sources
        return httpx.Response(200, json=data)

    async def scenario() -> None:
        client = GridClient("http://test", transport=httpx.MockTransport(respond))
        app = Console(client)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            assert "docker compose run --rm import" in str(app.query_one("#notice", Static).content)
            sources.append(
                {
                    "id": "1",
                    "name": "Solar",
                    "total_capacity_mw": "10",
                    "available_capacity_mw": "10",
                }
            )
            consumers.extend(
                {
                    "id": i,
                    "name": f"Site {i}",
                    "priority": 1,
                    "is_active": False,
                    "allocation_status": "unallocated",
                    "allocations": [
                        {
                            "source_id": "1",
                            "required_capacity_mw": "2",
                            "allocated_capacity_mw": "0",
                        }
                    ],
                }
                for i in range(1, 13)
            )
            await pilot.press("r", "2")
            assert len(app.visible_rows) == 10
            assert [r.consumer_id for r in app.visible_rows] == list(range(1, 11))
            widths = [column.width for column in app.table.columns.values()]
            await pilot.click("#sort")
            assert app.visible_rows[1].cells[1] == "Site 10"
            for y in range(1, 5):
                await pilot.hover(app.table, offset=(5, y))
                assert [col.width for col in app.table.columns.values()] == widths
                assert all(row.height == 1 for row in app.table.rows.values())
            assert app.visible_rows[0].unmet == 0
            await pilot.click("#next")
            assert len(app.visible_rows) == 2
            assert [col.width for col in app.table.columns.values()] == widths
            await pilot.press("enter")
            assert not isinstance(app.screen, Dialog)
            await pilot.press("1", "3")
            assert app.view_name == "allocations"
            await pilot.press("u")
            assert not app.visible_rows
            await pilot.press("u", "slash", "1", "2")
            assert len(app.visible_rows) == 1
            assert app.visible_rows[0].consumer_id == 12

    asyncio.run(scenario())


def test_source_columns_sort_numerically_and_reverse() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/consumers"):
            return httpx.Response(200, json=[])
        return httpx.Response(
            200,
            json=[
                {"id": "10", "name": "Wind", "total_capacity_mw": 500, "available_capacity_mw": 2},
                {
                    "id": "2",
                    "name": "Solar",
                    "total_capacity_mw": 1000,
                    "available_capacity_mw": 10,
                },
            ],
        )

    async def scenario() -> None:
        client = GridClient("http://test", transport=httpx.MockTransport(respond))
        app = Console(client)
        async with app.run_test(size=(80, 24)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.visible_rows[0].cells[0] == "2"
            assert str(app.query_one("#summary", Static).content) == (
                "Capacity: 1,500 Mw   Allocated: 1,488 Mw   Active Consumers: 0/0"
            )
            await pilot.click(app.table, offset=(1, 0))
            assert app.visible_rows[0].cells[0] == "10"
            await pilot.press("s", "s")
            assert app.visible_rows[0].cells[2] == "500"
            await pilot.press("s", "s")
            assert app.visible_rows[0].cells[4] == "2"

    asyncio.run(scenario())


def test_actions_update_in_place_and_bulk_requires_confirmation() -> None:
    mutations = []
    active = False

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal active
        path = request.url.path
        if request.method != "GET":
            mutations.append((request.method, path))
            active = request.method == "PUT"
            return httpx.Response(200, json={})
        if path == "/api/v1/grid/strategy-comparison":
            return httpx.Response(
                200,
                json={
                    "partial": {"1": {"1": "10"}} if active else {},
                    "all_or_nothing": {"1": {}} if active else {},
                },
            )
        if path == "/api/v1/consumers":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 1,
                        "name": "Factory",
                        "priority": 1,
                        "is_active": active,
                        "allocation_status": "partially_allocated" if active else "unallocated",
                        "allocations": [
                            {
                                "source_id": "1",
                                "required_capacity_mw": "12",
                                "allocated_capacity_mw": "10" if active else "0",
                            }
                        ],
                    }
                ],
            )
        assert path == "/api/v1/sources"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "1",
                    "name": "Solar",
                    "total_capacity_mw": "10",
                    "available_capacity_mw": "0" if active else "10",
                }
            ],
        )

    async def scenario() -> None:
        client = GridClient("http://test", transport=httpx.MockTransport(respond))
        app = Console(client)
        async with app.run_test(size=(80, 24)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.press("2", "a")
            await app.workers.wait_for_complete()
            assert not isinstance(app.screen, Dialog)
            assert app.visible_rows[0].cells[4] == "10 / 12"
            await pilot.press("4", "d")
            await app.workers.wait_for_complete()
            assert app.visible_rows[0].cells == ("Factory", "12", "10", "0")
            assert app.visible_rows[0].differs
            assert not app.query_one("#actions").display
            await pilot.press("2")
            await pilot.click("#stop")
            await pilot.click("#close")
            assert mutations == [("PUT", "/api/v1/consumers/1/activation")]
            await pilot.click("#stop")
            await pilot.click("#confirm")
            await app.workers.wait_for_complete()
            assert mutations[-1] == ("DELETE", "/api/v1/consumers/all/activation")
            assert app.grid.available == 10
            await pilot.press("4")
            await app.workers.wait_for_complete()
            assert not app.visible_rows
            assert "No active consumers" in str(app.query_one("#notice", Static).content)

    asyncio.run(scenario())
