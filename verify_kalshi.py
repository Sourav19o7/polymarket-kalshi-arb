"""Verify the live Kalshi read path against the demo (or prod) API.

Usage:
    cp .env.example .env          # then fill in KALSHI_* values
    .venv/bin/python verify_kalshi.py KXFEDDECISION-25DEC-C

Reads KALSHI_API_KEY_ID, KALSHI_PRIVATE_KEY_PATH, KALSHI_ENV from .env, signs a
request, fetches the order book for the given ticker, and prints the normalized
top of book for both outcomes. Proves auth + normalization work end-to-end.
"""
import asyncio
import sys

from dotenv import load_dotenv

from arb.adapters.base import Outcome
from arb.adapters.kalshi import KalshiAdapter
from arb.clients import build_kalshi_http


async def main(ticker: str) -> None:
    load_dotenv()
    http, base = build_kalshi_http()
    if http.auth is None:
        print("ERROR: set KALSHI_API_KEY_ID and KALSHI_PRIVATE_KEY_PATH in .env first.")
        return
    adapter = KalshiAdapter(http, base, ticker=ticker)
    print(f"Fetching order book for {ticker} from {base} ...\n")
    try:
        yes = await adapter.get_order_book(ticker, Outcome.YES)
        no = await adapter.get_order_book(ticker, Outcome.NO)
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        print("If this is a 401, recheck the key id / private key. "
              "If 404, the ticker is wrong for this environment.")
        return
    finally:
        await http.aclose()

    def top(book):
        a = book.best_ask()
        return f"best buyable ask = {a.price:.3f} (size {a.size:g})" if a else "no asks"

    print(f"YES  {top(yes)}")
    print(f"NO   {top(no)}")
    print("\nRead path OK — auth signed, prices normalized to dollars.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python verify_kalshi.py <KALSHI_TICKER>")
        raise SystemExit(1)
    asyncio.run(main(sys.argv[1]))
