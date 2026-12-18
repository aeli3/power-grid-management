"""Rows and totals derived from API responses. All quantities are MW."""

from dataclasses import dataclass
from decimal import Decimal

from .models import Grid

COLUMNS = {
    "sources": ("ID", "Source", "Total MW", "Used MW", "Free MW", "Usage"),
    "consumers": ("ID", "Consumer", "Priority", "Status", "Used / req MW", "Unmet MW"),
    "allocations": ("Consumer", "Source", "Required MW", "Used MW", "Unmet MW", "Active"),
    "compare": ("Consumer", "Required MW", "Partial MW", "All or nothing MW"),
}
STATUSES = {"fully_allocated": "Full", "partially_allocated": "Partial", "unallocated": "Waiting"}


def mw(value: Decimal) -> str:
    return f"{value:,.6f}".rstrip("0").rstrip(".")


@dataclass
class Row:
    cells: tuple[str, ...]
    sort_values: tuple[str | int | Decimal, ...]
    unmet: Decimal
    consumer_id: int | None = None
    active: bool = False
    differs: bool = False

    def sort_key(self, index: int) -> tuple[int, str | int | Decimal]:
        value = self.sort_values[index]
        if isinstance(value, str):
            if index == 0 and self.consumer_id is None and value.isdecimal():
                return (0, int(value))
            return (1, value.casefold())
        return (0, value)


def comparison_rows(grid: Grid) -> list[Row]:
    preview = grid.comparison
    if preview is None:
        return []
    rows = []
    # The preview's IDs represent the active set at the instant of the simulation.
    for consumer in grid.consumers:
        if consumer.id not in preview.partial:
            continue
        partial = preview.partial[consumer.id]
        complete = preview.all_or_nothing[consumer.id]
        amounts = (
            consumer.required,
            sum(partial.values(), Decimal(0)),
            sum(complete.values(), Decimal(0)),
        )
        rows.append(
            Row(
                (consumer.name, *map(mw, amounts)),
                (consumer.name, *amounts),
                Decimal(0),
                consumer.id,
                differs=partial != complete,
            )
        )
    return rows


def comparison_summary(grid: Grid) -> str:
    preview = grid.comparison
    if preview is None:
        return ""
    active = [c for c in grid.consumers if c.id in preview.partial]
    required = sum((c.required for c in active), Decimal(0))
    partial = sum((v for grant in preview.partial.values() for v in grant.values()), Decimal(0))
    complete = sum(
        (v for grant in preview.all_or_nothing.values() for v in grant.values()), Decimal(0)
    )
    capacity = grid.capacity
    return "\n".join(
        [
            f"Read-only  ·  Active consumers: {len(active)}  ·  Starting from zero reservations",
            f"{'MW':<18}{'Partial':>16}{'All or nothing':>20}",
            f"{'Allocated':<18}{mw(partial):>16}{mw(complete):>20}",
            f"{'Available':<18}{mw(capacity - partial):>16}{mw(capacity - complete):>20}",
            f"{'Unmet demand':<18}{mw(required - partial):>16}{mw(required - complete):>20}",
        ]
    )


def rows_for(grid: Grid, view: str) -> list[Row]:
    if view == "compare":
        return comparison_rows(grid)
    rows = []
    if view == "sources":
        shortfall = {s.id: Decimal(0) for s in grid.sources}
        for c in grid.consumers:
            if c.is_active:
                for a in c.allocations:
                    shortfall[a.source_id] += a.required_capacity_mw - a.allocated_capacity_mw
        for source in grid.sources:
            free = source.available_capacity_mw
            total = source.total_capacity_mw
            used = total - free
            cells = (source.id, source.name, mw(total), mw(used), mw(free), f"{used / total:.1%}")
            values = (source.id, source.name, total, used, free, used / total)
            rows.append(Row(cells, values, shortfall[source.id]))
        return rows

    names = {s.id: s.name for s in grid.sources}
    for c in grid.consumers:
        if view == "consumers":
            status = STATUSES[c.allocation_status] if c.is_active else "Inactive"
            cells = (
                str(c.id),
                c.name,
                str(c.priority),
                status,
                f"{mw(c.allocated)} / {mw(c.required)}",
                mw(c.unmet),
            )
            values = (c.id, c.name, c.priority, status, c.allocated, c.unmet)
            rows.append(Row(cells, values, c.unmet, c.id, c.is_active))
            continue
        for a in c.allocations:
            required = a.required_capacity_mw
            base = (c.name, names[a.source_id], mw(required))
            used = a.allocated_capacity_mw
            gap = required - used if c.is_active else Decimal(0)
            cells = (*base, mw(used), mw(gap), "Yes" if c.is_active else "No")
            values = (c.name, names[a.source_id], required, used, gap, c.is_active)
            rows.append(Row(cells, values, gap, c.id, c.is_active))
    return rows


def summary(grid: Grid) -> str:
    active = sum(c.is_active for c in grid.consumers)
    return (
        f"Capacity: {mw(grid.capacity)} Mw   Allocated: {mw(grid.capacity - grid.available)} Mw   "
        f"Active Consumers: {active}/{len(grid.consumers)}"
    )
