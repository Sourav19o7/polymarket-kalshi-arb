import time

import pytest

from arb.dashboard import Dashboard
from arb.monitor import Monitor, PairState
from arb.executor import Executor
from arb.models import MarketPair, Opportunity, Order, Side


def _monitor_with_opp():
    pair = MarketPair("Demo", "y", "n", "K")
    mon = Monitor.__new__(Monitor)
    mon._pairs = [pair]
    mon._stale_seconds = 10
    opp = Opportunity(
        "Demo",
        (Order("polymarket", "YES", Side.BUY, 0.48, 100),
         Order("kalshi", "NO", Side.BUY, 0.49, 100)),
        max_size=100, net_profit=3.0, net_profit_pct=3.1,
    )
    mon.state = {"Demo": PairState(pair, opportunity=opp, updated_at=time.time())}
    return mon


async def _idle_run(self, *a):
    import asyncio
    while True:
        await asyncio.sleep(3600)


@pytest.mark.asyncio
async def test_dashboard_stages_selected_row(monkeypatch):
    monkeypatch.setattr(Monitor, "run", _idle_run)
    mon = _monitor_with_opp()
    app = Dashboard(mon, Executor({}, revalidate=lambda: None), interval=1.0)
    async with app.run_test() as pilot:
        await pilot.pause()
        app._refresh()
        await pilot.pause()
        app.action_stage()
        await pilot.pause()
        assert app._staged is not None
        assert app._staged.pair_label == "Demo"


@pytest.mark.asyncio
async def test_dashboard_stage_on_empty_table_does_not_crash(monkeypatch):
    monkeypatch.setattr(Monitor, "run", _idle_run)
    mon = _monitor_with_opp()
    app = Dashboard(mon, Executor({}, revalidate=lambda: None), interval=1.0)
    async with app.run_test() as pilot:
        await pilot.pause()
        # Table not yet refreshed -> empty. Staging must be a safe no-op.
        app.action_stage()
        assert app._staged is None
