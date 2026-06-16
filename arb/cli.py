from __future__ import annotations

import httpx

from arb.config import Settings
from arb.pairs import load_pairs
from arb.fees import polymarket_fee, kalshi_fee
from arb.monitor import Monitor
from arb.executor import Executor
from arb.dashboard import Dashboard
from arb.adapters.polymarket import PolymarketAdapter
from arb.adapters.kalshi import KalshiAdapter


def build_polymarket_client():
    """Construct a py-clob-client from env. See py-clob-client docs for the
    exact auth flow (API creds derived from your Polygon private key)."""
    import os
    from py_clob_client.client import ClobClient
    return ClobClient(
        host="https://clob.polymarket.com",
        key=os.environ["POLY_PRIVATE_KEY"],
        chain_id=137,
        funder=os.environ.get("POLY_FUNDER_ADDRESS"),
    )


def build_kalshi_http() -> tuple[httpx.AsyncClient, str]:
    import os
    env = os.getenv("KALSHI_ENV", "demo")
    base = ("https://demo-api.kalshi.co" if env == "demo"
            else "https://api.elections.kalshi.com")
    # NOTE: Kalshi uses request signing with your private key; add the signing
    # auth hook here per the current Kalshi API docs before live trading.
    return httpx.AsyncClient(timeout=10.0), base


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
