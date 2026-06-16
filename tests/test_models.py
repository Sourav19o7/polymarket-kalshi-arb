from arb.models import Level, OrderBook, MarketPair, Order, Opportunity, Side


def test_orderbook_best_ask_is_lowest():
    book = OrderBook(
        bids=(Level(0.40, 100),),
        asks=(Level(0.55, 50), Level(0.58, 200)),
        timestamp=1000.0,
    )
    assert book.best_ask().price == 0.55
    assert book.best_bid().price == 0.40


def test_orderbook_empty_sides_return_none():
    book = OrderBook(bids=(), asks=(), timestamp=1000.0)
    assert book.best_ask() is None
    assert book.best_bid() is None


def test_order_and_opportunity_are_constructable():
    o = Order(platform="kalshi", outcome="YES", side=Side.BUY, price=0.55, size=10)
    opp = Opportunity(
        pair_label="X",
        legs=(o,),
        max_size=10,
        net_profit=1.5,
        net_profit_pct=2.0,
    )
    assert opp.legs[0].price == 0.55
    assert opp.net_profit_pct == 2.0


def test_settings_reads_env(monkeypatch):
    from arb.config import Settings
    monkeypatch.setenv("POLL_INTERVAL_SECONDS", "5")
    monkeypatch.setenv("MIN_PROFIT_PCT", "2.5")
    monkeypatch.setenv("MAX_CAPITAL_PER_TRADE", "300")
    monkeypatch.setenv("STALE_DATA_SECONDS", "8")
    s = Settings.from_env()
    assert s.poll_interval_seconds == 5
    assert s.min_profit_pct == 2.5
    assert s.max_capital_per_trade == 300
    assert s.stale_data_seconds == 8
