"""Headless live arbitrage scan over pairs.yaml — the detector without the UI.

Pulls real order books from Polymarket + Kalshi for every pair, runs the engine,
and prints a one-shot table. Use this to confirm edges before running the live
dashboard (`python -m arb.cli`). Loops with --watch.

Usage:
    KALSHI_ENV=prod .venv/bin/python live_scan.py
    KALSHI_ENV=prod .venv/bin/python live_scan.py --watch
"""
import asyncio
import sys

from dotenv import load_dotenv

from arb.config import Settings
from arb.pairs import load_pairs
from arb.fees import polymarket_fee, kalshi_fee
from arb.monitor import Monitor
from arb.adapters.polymarket import PolymarketAdapter
from arb.adapters.kalshi import KalshiAdapter
from arb.clients import build_polymarket_http, build_kalshi_http


def _print_table(monitor: Monitor) -> None:
    print(f"\n{'PAIR':<34} {'DIRECTION':<28} {'SIZE':>8} {'NET $':>9} {'NET %':>7}  STATUS")
    print("-" * 100)
    for label, st in monitor.state.items():
        if st.error:
            status = f"ERR {st.error[:30]}"
        elif st.stale:
            status = "STALE"
        else:
            status = "ok"
        opp = st.opportunity
        if opp:
            direction = " + ".join(f"{l.platform[:4]}:{l.outcome}@{l.price:.3f}"
                                   for l in opp.legs)
            print(f"{label[:34]:<34} {direction:<28} {opp.max_size:>8.0f} "
                  f"{opp.net_profit:>9.2f} {opp.net_profit_pct:>6.2f}%  {status}")
        else:
            print(f"{label[:34]:<34} {'(no profitable arb)':<28} {'-':>8} "
                  f"{'-':>9} {'-':>7}  {status}")


async def main(watch: bool) -> None:
    load_dotenv()
    settings = Settings.from_env()
    pairs = load_pairs("pairs.yaml")
    if not pairs:
        print("pairs.yaml has no pairs. Add some (see pairs.example.yaml / "
              "use `python -m arb.discovery`).")
        return

    poly_http, _ = build_polymarket_http()
    kalshi_http, kalshi_base = build_kalshi_http()
    poly = PolymarketAdapter(poly_http)
    kalshi = KalshiAdapter(kalshi_http, kalshi_base)

    monitor = Monitor(
        pairs, poly, kalshi,
        poly_fee=polymarket_fee, kalshi_fee=kalshi_fee,
        min_profit_pct=0.0,                      # show everything in a scan
        stale_seconds=settings.stale_data_seconds,
    )
    try:
        while True:
            await monitor.scan_once()
            _print_table(monitor)
            if not watch:
                break
            await asyncio.sleep(settings.poll_interval_seconds)
    finally:
        await poly_http.aclose()
        await kalshi_http.aclose()


if __name__ == "__main__":
    asyncio.run(main("--watch" in sys.argv))
