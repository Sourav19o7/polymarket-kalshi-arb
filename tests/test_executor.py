import pytest

from arb.models import Opportunity, Order, Side
from arb.executor import Executor, ExecutionResult


def make_opp():
    yes = Order("polymarket", "YES", Side.BUY, 0.52, 50)
    no = Order("kalshi", "NO", Side.BUY, 0.43, 30)  # less liquid (smaller)
    return Opportunity("T", (yes, no), max_size=30, net_profit=1.5, net_profit_pct=3.0)


class FakeExchange:
    def __init__(self, name, fail_on_place=False, filled=None):
        self.name = name
        self._fail = fail_on_place
        self._filled = filled
        self.placed = []
    async def place_order(self, order):
        self.placed.append(order)
        if self._fail:
            raise RuntimeError("rejected")
        return {"filled": self._filled if self._filled is not None else order.size}
    async def get_order_book(self, ref, outcome): ...
    async def get_balances(self): return {}


@pytest.mark.asyncio
async def test_executor_submits_both_legs_on_success():
    opp = make_opp()
    poly = FakeExchange("polymarket")
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi}, revalidate=lambda: opp)
    result = await ex.execute(opp)
    assert result.success is True
    assert len(poly.placed) == 1 and len(kalshi.placed) == 1


@pytest.mark.asyncio
async def test_executor_aborts_if_revalidation_returns_none():
    opp = make_opp()
    poly = FakeExchange("polymarket")
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi}, revalidate=lambda: None)
    result = await ex.execute(opp)
    assert result.success is False
    assert result.aborted is True
    assert poly.placed == [] and kalshi.placed == []


@pytest.mark.asyncio
async def test_executor_flags_unwind_when_second_leg_fails():
    opp = make_opp()
    # less-liquid leg (kalshi, size 30) submitted first and fills;
    # second leg (polymarket) rejected -> exposed, must surface unwind.
    poly = FakeExchange("polymarket", fail_on_place=True)
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi}, revalidate=lambda: opp)
    result = await ex.execute(opp)
    assert result.success is False
    assert result.exposed_leg is not None
    assert result.exposed_leg.platform == "kalshi"  # the one that filled
    assert result.unwind_order is not None
    assert result.unwind_order.side == Side.SELL
