from __future__ import annotations

import asyncio

from textual.app import App, ComposeResult
from textual.widgets import DataTable, Footer, Header, Static

from arb.executor import Executor
from arb.monitor import Monitor


class Dashboard(App):
    BINDINGS = [
        ("q", "quit", "Quit"),
        ("enter", "stage", "Stage selected"),
        ("c", "confirm", "CONFIRM submit"),
        ("x", "cancel_stage", "Cancel stage"),
    ]

    def __init__(self, monitor: Monitor, executor: Executor, interval: float):
        super().__init__()
        self._monitor = monitor
        self._executor = executor
        self._interval = interval
        self._staged = None  # currently staged Opportunity

    def compose(self) -> ComposeResult:
        yield Header()
        yield DataTable(id="table")
        yield Static("", id="stage")
        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#table", DataTable)
        table.add_columns("Pair", "Dir", "Size", "Net $", "Net %", "Status")
        self.set_interval(self._interval, self._refresh)
        asyncio.create_task(self._monitor.run(self._interval))

    def _refresh(self) -> None:
        table = self.query_one("#table", DataTable)
        table.clear()
        for label, st in self._monitor.state.items():
            opp = st.opportunity
            if st.error:
                status = f"ERR {st.error[:20]}"
            elif st.stale:
                status = "STALE"
            else:
                status = "ok"
            if opp:
                direction = "/".join(f"{l.platform[:4]}:{l.outcome}" for l in opp.legs)
                table.add_row(label, direction, f"{opp.max_size:g}",
                              f"{opp.net_profit:.2f}", f"{opp.net_profit_pct:.2f}",
                              status, key=label)
            else:
                table.add_row(label, "-", "-", "-", "-", status, key=label)

    def action_stage(self) -> None:
        table = self.query_one("#table", DataTable)
        if table.row_count == 0:
            return
        try:
            label = table.get_row_at(table.cursor_row)[0]
        except Exception:
            return
        st = self._monitor.state.get(label)
        if st and st.opportunity and not st.stale:
            self._staged = st.opportunity
            legs = "  ".join(
                f"{l.platform} {l.outcome} BUY {l.size:g}@{l.price:.3f}"
                for l in self._staged.legs
            )
            self.query_one("#stage", Static).update(
                f"STAGED: {label}\n{legs}\nNet ${self._staged.net_profit:.2f} "
                f"({self._staged.net_profit_pct:.2f}%)\nPress 'c' to CONFIRM, 'x' to cancel."
            )

    async def action_confirm(self) -> None:
        if not self._staged:
            return
        label = self._staged.pair_label
        self._executor._revalidate = lambda: (
            self._monitor.state[label].opportunity
            if not self._monitor.state[label].stale else None
        )
        result = await self._executor.execute(self._staged)
        self.query_one("#stage", Static).update(result.message)
        self._staged = None

    def action_cancel_stage(self) -> None:
        self._staged = None
        self.query_one("#stage", Static).update("Stage cancelled.")
