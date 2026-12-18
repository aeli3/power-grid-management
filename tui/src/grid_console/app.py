from functools import partial
from typing import ClassVar

import httpx
from rich.cells import cell_len
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.theme import Theme
from textual.widgets import Button, DataTable, Footer, Input, Static, Tab, Tabs

from .client import GridClient
from .dialog import Dialog
from .models import Grid
from .views import COLUMNS, Row, comparison_summary, rows_for, summary

HELP = """1-4   Switch views       R   Refresh       Q   Quit
↑ ↓   Select a row
[ ]   Previous / next page
/     Search visible columns    Esc   Leave search
U     Filter rows        S   Cycle sort columns
Click a column header to sort. Click again to reverse.

On Consumers, A activates and D deactivates the selected row.
Bulk actions apply to everyone, including hidden rows.

Inactive consumers do not count towards unmet demand.
Priority 1 is served first. Existing reservations are preserved.

Compare runs both policies from zero for active consumers.
Bold rows differ. U shows only differences. Totals cover all rows."""


class Console(App):
    ENABLE_COMMAND_PALETTE = False
    CSS_PATH = "console.tcss"
    BINDINGS: ClassVar = [
        Binding("1", "view('sources')", "Sources", show=False),
        Binding("2", "view('consumers')", "Consumers", show=False),
        Binding("3", "view('allocations')", "Allocations", show=False),
        Binding("4", "view('compare')", "Compare", show=False),
        ("r", "reload", "Refresh"),
        ("question_mark", "help", "Help"),
        ("q", "quit", "Quit"),
        ("slash", "search", "Search"),
        Binding("escape", "table", "Table", show=False),
        Binding("left_square_bracket", "page(-1)", "Previous", show=False),
        Binding("right_square_bracket", "page(1)", "Next", show=False),
        Binding("s", "sort", "Sort", show=False),
        ("u", "filter", "Filter"),
        Binding("a", "change(True)", "Activate", show=False),
        Binding("d", "change(False)", "Deactivate", show=False),
    ]
    PAGE_SIZE = 10

    def __init__(self, client: GridClient):
        super().__init__()
        self.client = client
        self.register_theme(
            Theme(
                name="mono",
                primary="#eeeeee",
                secondary="#bbbbbb",
                accent="#ffffff",
                foreground="#eeeeee",
                background="#000000",
                panel="#171717",
                surface="#111111",
                warning="#ffffff",
                error="#eeeeee",
                success="#dddddd",
                boost="#ffffff",
            )
        )
        self.theme = "mono"
        self.grid: Grid | None = None
        self.view_name = "sources"
        self.page = 0
        self.sort_index = 0
        self.descending = False
        self.filtered = False
        self.visible_rows: list[Row] = []
        self.busy = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="brand"):
            yield Static("Power Grid Management", id="wordmark")
            yield Static("Connecting…", id="connection", markup=False)
        yield Tabs(*(Tab(f"{i}  {name.title()}", id=name) for i, name in enumerate(COLUMNS, 1)))
        yield Static(id="summary", markup=False)
        with Horizontal(id="filters", classes="bar"):
            yield Input(placeholder="Search…", id="search", compact=True)
            yield Button("Unmet only", id="unmet", compact=True)
            yield Button("Sort · ID", id="sort", compact=True)
        yield Static(id="notice", markup=False)
        yield DataTable(cursor_type="row", header_height=1)
        with Horizontal(classes="bar", id="actions"):
            yield Button("Activate", id="activate", compact=True)
            yield Button("Deactivate", id="deactivate", compact=True)
            yield Button("Activate all", id="start", compact=True)
            yield Button("Deactivate all", id="stop", compact=True)
        with Horizontal(classes="bar", id="pages"):
            yield Static(id="count")
            yield Button("< Prev", id="prev", compact=True)
            yield Static(id="counter")
            yield Button("Next >", id="next", compact=True)
        yield Footer()

    def on_mount(self) -> None:
        self.table = self.query_one(DataTable)
        self.table.focus()
        self.draw()
        self.action_reload()

    async def on_unmount(self) -> None:
        await self.client.http.aclose()

    def action_view(self, name: str) -> None:
        self.query_one(Tabs).active = name

    @on(Tabs.TabActivated)
    def switch_view(self, event: Tabs.TabActivated) -> None:
        self.view_name = event.tab.id or "sources"
        self.page = self.sort_index = 0
        self.descending = False
        self.filtered = False
        self.query_one(Input).value = ""
        if self.view_name == "compare" and not self.busy:
            if self.grid:
                self.grid.comparison = None
            self.action_reload()
        self.draw()
        self.table.focus()

    def action_search(self) -> None:
        self.query_one(Input).focus()

    @on(Input.Submitted)
    def action_table(self) -> None:
        self.table.focus()

    @on(Input.Changed)
    def search_changed(self) -> None:
        self.page = 0
        self.draw()

    def action_help(self) -> None:
        if not self.busy:
            self.push_screen(Dialog("Keyboard & controls", HELP))

    def action_page(self, delta: int) -> None:
        self.page = max(0, self.page + delta)
        self.draw()
        self.table.focus()

    def action_filter(self) -> None:
        self.filtered = not self.filtered
        self.page = 0
        self.draw()

    def action_sort(self) -> None:
        self.sort_index = (self.sort_index + 1) % len(COLUMNS[self.view_name])
        self.descending = False
        self.page = 0
        self.draw()

    @on(DataTable.HeaderSelected)
    def sort_by_header(self, event: DataTable.HeaderSelected) -> None:
        self.descending = event.column_index == self.sort_index and not self.descending
        self.sort_index = event.column_index
        self.page = 0
        self.draw()

    def draw(self) -> None:
        grid = self.grid
        loaded = bool(grid and grid.sources)
        self.query_one("#connection", Static).update(
            "Updating…" if self.busy else "● Online" if grid else "Offline"
        )
        self.query_one("#actions").display = loaded and self.view_name == "consumers"
        self.query_one("#filters").display = loaded
        self.query_one("#pages").display = loaded
        self.query_one("#summary").display = loaded
        self.table.display = loaded
        notice = self.query_one("#notice", Static)
        notice.display = True
        self.visible_rows = []
        if not grid:
            notice.update(
                "Connecting…"
                if self.busy
                else "API unavailable. Check the API and press R to retry."
            )
            return
        if not grid.sources:
            notice.update(
                "No grid data found. In another terminal run:\n\n"
                "docker compose run --rm import\n\nPress R to refresh."
            )
            return

        comparing = self.view_name == "compare"
        all_rows = rows_for(grid, self.view_name)
        totals = self.query_one("#summary", Static)
        totals.set_class(comparing, "comparing")
        totals.update(comparison_summary(grid) if comparing else summary(grid))
        filter_label = "Differences only" if comparing else "Unmet only"
        self.query_one("#unmet", Button).label = "Show all" if self.filtered else filter_label
        columns = COLUMNS[self.view_name]
        label = columns[self.sort_index].split()[0]
        if self.view_name in ("sources", "consumers") and self.sort_index == 1:
            label = "Name"
        if comparing and self.sort_index == 3:
            label = "All-or-nothing"
        direction = "↓" if self.descending else "↑"
        self.query_one("#sort", Button).label = f"Sort · {label} {direction}"
        search = self.query_one(Input).value.casefold().strip()
        rows = [
            r
            for r in all_rows
            if (not self.filtered or (r.differs if comparing else r.unmet))
            and search in " ".join(r.cells).casefold()
        ]
        rows.sort(key=lambda row: row.sort_key(self.sort_index), reverse=self.descending)

        pages = max(1, (len(rows) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = min(self.page, pages - 1)
        start = self.page * self.PAGE_SIZE
        self.visible_rows = rows[start : start + self.PAGE_SIZE]
        index = self.table.cursor_row
        # Size columns from the entire dataset so sorting and paging cannot shift them.
        with self.batch_update():
            self.table.clear(columns=True)
            for i, label in enumerate(columns):
                width = max((cell_len(row.cells[i]) for row in all_rows), default=0)
                self.table.add_column(label, width=max(cell_len(label), width))
            for row in self.visible_rows:
                style = "bold" if row.differs else ""
                self.table.add_row(
                    *(Text(cell, style=style, no_wrap=True) for cell in row.cells), height=1
                )
            self.table.move_cursor(row=min(index, max(0, len(self.visible_rows) - 1)))
        self.query_one("#count", Static).update(f"{len(rows)} rows")
        self.query_one("#counter", Static).update(f"{self.page + 1} / {pages}")
        self.query_one("#prev", Button).disabled = self.page == 0
        self.query_one("#next", Button).disabled = self.page + 1 == pages
        notice.display = not rows
        if comparing and not all_rows:
            notice.update(
                "Loading comparison…"
                if grid.comparison is None
                else "No active consumers. Activate a consumer on tab 2 to compare policies."
            )
        elif comparing and self.filtered and not search:
            notice.update("Both policies give the same allocations.")
        else:
            notice.update("No matching rows.")
        self.update_actions()

    def selected(self) -> Row | None:
        if 0 <= self.table.cursor_row < len(self.visible_rows):
            return self.visible_rows[self.table.cursor_row]
        return None

    @on(DataTable.RowHighlighted)
    def update_actions(self) -> None:
        row = self.selected()
        self.query_one("#activate", Button).disabled = self.busy or not row or row.active
        self.query_one("#deactivate", Button).disabled = self.busy or not row or not row.active
        self.query_one("#start", Button).disabled = self.busy
        self.query_one("#stop", Button).disabled = self.busy

    def on_button_pressed(self, event: Button.Pressed) -> None:
        match event.button.id:
            case "next":
                self.action_page(1)
            case "prev":
                self.action_page(-1)
            case "activate" | "deactivate":
                self.action_change(event.button.id == "activate")
            case "start" | "stop":
                active = event.button.id == "start"
                label = "Activate all" if active else "Deactivate all"
                self.push_screen(
                    Dialog(label, "Apply to ALL consumers, including filtered rows?", label),
                    partial(self.confirm_bulk, active),
                )
            case "unmet":
                self.action_filter()
            case "sort":
                self.action_sort()

    def confirm_bulk(self, active: bool, confirmed: bool | None) -> None:
        if confirmed:
            self.request(active=active)

    def action_change(self, active: bool) -> None:
        row = self.selected()
        if self.view_name == "consumers" and row and row.active != active:
            self.request(row.consumer_id, active)

    def action_reload(self) -> None:
        self.request()

    @work
    async def request(self, consumer_id: int | None = None, active: bool | None = None) -> None:
        if self.busy:
            return
        self.busy = True
        self.draw()
        dialog = None
        try:
            if active is not None:
                await self.client.set_active(consumer_id, active)
            self.grid = await self.client.load()
            if self.view_name == "compare" and self.grid.sources:
                self.grid.comparison = await self.client.compare()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            self.grid = None
            dialog = Dialog(
                "Request failed", f"{exc}\n\nPress R to check current state before retrying."
            )
        finally:
            self.busy = False
            self.draw()
            self.table.focus()
        if dialog:
            self.push_screen(dialog)
