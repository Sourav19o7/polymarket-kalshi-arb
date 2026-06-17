from __future__ import annotations

from arb.config import Settings
from arb.pairs import load_pairs
from arb.fees import polymarket_fee, kalshi_fee
from arb.monitor import Monitor
from arb.executor import Executor
from arb.dashboard import Dashboard
from arb.clients import build_polymarket_client, build_kalshi_http
from arb.adapters.polymarket import PolymarketAdapter
from arb.adapters.kalshi import KalshiAdapter


def main() -> None:
    settings = Settings.from_env()
    pairs = load_pairs("pairs.yaml")

    poly_client = build_polymarket_client()
    poly = PolymarketAdapter(poly_client)
    kalshi_http, kalshi_base = build_kalshi_http()
    kalshi = KalshiAdapter(kalshi_http, kalshi_base)

    monitor = Monitor(
        pairs, poly, kalshi,
        poly_fee=polymarket_fee, kalshi_fee=kalshi_fee,
        min_profit_pct=settings.min_profit_pct,
        stale_seconds=settings.stale_data_seconds,
    )
    executor = Executor(
        {"polymarket": poly, "kalshi": kalshi},
        revalidate=lambda: None,  # dashboard rebinds this to live state at confirm
    )

    app = Dashboard(monitor, executor, interval=settings.poll_interval_seconds)
    app.run()


if __name__ == "__main__":
    main()
