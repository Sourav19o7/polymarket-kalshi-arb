"""Offline end-to-end detection demo — no credentials needed.

Feeds synthetic order books through the real Monitor + engine and prints what
the dashboard would show. Run: python demo_detect.py
"""
import asyncio
import time

from arb.adapters.base import Outcome
from arb.fees import polymarket_fee, kalshi_fee
from arb.models import Level, OrderBook, MarketPair
from arb.monitor import Monitor


class FakeExchange:
    """Stand-in for a real adapter, serving fixed normalized books."""
    def __init__(self, name, books):
        self.name = name
        self._books = books

    async def get_order_book(self, ref, outcome):
        return self._books[(ref, outcome)]

    async def place_order(self, order):
        return {"filled": order.size}

    async def get_balances(self):
        return {}


async def main():
    ts = time.time()
    pairs = [
        MarketPair("Fed cuts rates in July", "polyYES1", "polyNO1", "FED-JUL"),
        MarketPair("No-arb control market", "polyYES2", "polyNO2", "CTRL"),
    ]

    # Pair 1: a real edge. Cheapest combo = YES on Kalshi (0.46) + NO on Poly (0.49)
    # = 0.95 -> ~5% gross. Depth limited: only 40 contracts at the good Kalshi level.
    poly = FakeExchange("polymarket", {
        ("polyYES1", Outcome.YES): OrderBook((), (Level(0.55, 200),), ts),
        ("polyNO1",  Outcome.NO):  OrderBook((), (Level(0.49, 80), Level(0.53, 300)), ts),
        ("polyYES2", Outcome.YES): OrderBook((), (Level(0.50, 200),), ts),
        ("polyNO2",  Outcome.NO):  OrderBook((), (Level(0.52, 200),), ts),
    })
    kalshi = FakeExchange("kalshi", {
        ("FED-JUL", Outcome.YES): OrderBook((), (Level(0.46, 40), Level(0.52, 500)), ts),
        ("FED-JUL", Outcome.NO):  OrderBook((), (Level(0.58, 500),), ts),
        ("CTRL",    Outcome.YES): OrderBook((), (Level(0.51, 200),), ts),
        ("CTRL",    Outcome.NO):  OrderBook((), (Level(0.52, 200),), ts),
    })

    mon = Monitor(pairs, poly, kalshi, poly_fee=polymarket_fee, kalshi_fee=kalshi_fee,
                  min_profit_pct=1.0, stale_seconds=10)
    await mon.scan_once()

    print(f"{'PAIR':<28} {'DIRECTION':<26} {'SIZE':>6} {'NET $':>8} {'NET %':>7}")
    print("-" * 78)
    for label, st in mon.state.items():
        opp = st.opportunity
        if opp:
            direction = " + ".join(f"{l.platform[:4]}:{l.outcome}@{l.price:.3f}"
                                   for l in opp.legs)
            print(f"{label:<28} {direction:<26} {opp.max_size:>6.0f} "
                  f"{opp.net_profit:>8.2f} {opp.net_profit_pct:>6.2f}%")
        else:
            print(f"{label:<28} {'(no profitable arb)':<26} {'-':>6} {'-':>8} {'-':>7}")


if __name__ == "__main__":
    asyncio.run(main())
