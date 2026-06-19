import time

import pytest

from arb.adapters.base import Exchange, Outcome
from arb.models import Level, OrderBook, MarketPair
from arb.fees import zero_fee


def test_outcome_enum_values():
    assert Outcome.YES.value == "YES"
    assert Outcome.NO.value == "NO"


def test_exchange_is_a_protocol():
    class Dummy:
        name = "dummy"
        async def get_order_book(self, ref, outcome): ...
        async def place_order(self, order): ...
        async def get_balances(self): ...
    assert isinstance(Dummy(), Exchange)


def test_polymarket_normalize_book_sorts_and_floats():
    from arb.adapters.polymarket import normalize_book
    raw = {
        "bids": [{"price": "0.40", "size": "100"}, {"price": "0.45", "size": "10"}],
        "asks": [{"price": "0.58", "size": "200"}, {"price": "0.55", "size": "50"}],
    }
    book = normalize_book(raw, timestamp=1000.0)
    assert [a.price for a in book.asks] == [0.55, 0.58]
    assert [b.price for b in book.bids] == [0.45, 0.40]
    assert book.asks[0].size == 50.0
    assert book.timestamp == 1000.0


def test_kalshi_normalize_dollars_format_derives_buyable_asks():
    # Current Kalshi API: orderbook_fp with yes_dollars/no_dollars (dollar strings).
    from arb.adapters.kalshi import normalize_book
    raw = {"yes_dollars": [["0.55", "100"], ["0.54", "200"]],
           "no_dollars": [["0.40", "50"], ["0.38", "70"]]}
    yes_book = normalize_book(raw, Outcome.YES, timestamp=1000.0)
    # buyable YES asks derived from NO bids: 1-0.40=0.60 (size50), 1-0.38=0.62 (size70)
    assert [round(a.price, 2) for a in yes_book.asks] == [0.60, 0.62]
    assert yes_book.asks[0].size == 50

    no_book = normalize_book(raw, Outcome.NO, timestamp=1000.0)
    # buyable NO asks derived from YES bids: 1-0.55=0.45 (size100), 1-0.54=0.46 (size200)
    assert [round(a.price, 2) for a in no_book.asks] == [0.45, 0.46]
    assert no_book.asks[0].size == 100


def test_kalshi_normalize_legacy_cents_format_still_supported():
    from arb.adapters.kalshi import normalize_book
    raw = {"yes": [[55, 100]], "no": [[40, 50]]}
    yes_book = normalize_book(raw, Outcome.YES, timestamp=1000.0)
    assert round(yes_book.asks[0].price, 2) == 0.60  # 1 - 0.40
    assert yes_book.asks[0].size == 50


def test_kalshi_normalize_matches_live_prod_sample():
    # Real prod book observed 2026-06-17: no bid at $0.77 -> YES ask should be 0.23.
    from arb.adapters.kalshi import normalize_book
    raw = {"no_dollars": [["0.7700", "4000.00"]], "yes_dollars": []}
    yes_book = normalize_book(raw, Outcome.YES, timestamp=1000.0)
    assert round(yes_book.asks[0].price, 4) == 0.23
    assert yes_book.asks[0].size == 4000.0
    # No yes bids -> NO is unbuyable here (no asks).
    no_book = normalize_book(raw, Outcome.NO, timestamp=1000.0)
    assert no_book.asks == ()


class FakeExchange:
    def __init__(self, name, books, fail=False):
        self.name = name
        self._books = books  # dict[(ref, Outcome)] -> OrderBook
        self._fail = fail
    async def get_order_book(self, ref, outcome):
        if self._fail:
            raise RuntimeError("boom")
        return self._books[(ref, outcome)]
    async def place_order(self, order): ...
    async def get_balances(self): return {}


@pytest.mark.asyncio
async def test_monitor_scan_populates_opportunity():
    from arb.monitor import Monitor
    ts = time.time()
    pair = MarketPair("T", "polyYES", "polyNO", "K-TICK")
    poly = FakeExchange("polymarket", {
        ("polyYES", Outcome.YES): OrderBook((), (Level(0.52, 100),), ts),
        ("polyNO", Outcome.NO): OrderBook((), (Level(0.60, 100),), ts),
    })
    kalshi = FakeExchange("kalshi", {
        ("K-TICK", Outcome.YES): OrderBook((), (Level(0.61, 100),), ts),
        ("K-TICK", Outcome.NO): OrderBook((), (Level(0.43, 100),), ts),
    })
    mon = Monitor([pair], poly, kalshi, poly_fee=zero_fee, kalshi_fee=zero_fee,
                  min_profit_pct=0.0, stale_seconds=10)
    await mon.scan_once()
    row = mon.state["T"]
    assert row.opportunity is not None
    assert row.opportunity.max_size == 100
    assert row.error is None


@pytest.mark.asyncio
async def test_monitor_marks_error_on_adapter_failure():
    from arb.monitor import Monitor
    pair = MarketPair("T", "polyYES", "polyNO", "K-TICK")
    poly = FakeExchange("polymarket", {}, fail=True)
    kalshi = FakeExchange("kalshi", {}, fail=True)
    mon = Monitor([pair], poly, kalshi, poly_fee=zero_fee, kalshi_fee=zero_fee,
                  min_profit_pct=0.0, stale_seconds=10)
    await mon.scan_once()
    row = mon.state["T"]
    assert row.opportunity is None
    assert row.error is not None
