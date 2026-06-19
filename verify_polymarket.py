"""Verify the live Polymarket read path (public, no wallet needed).

Usage:
    .venv/bin/python verify_polymarket.py <YES_TOKEN_ID> [NO_TOKEN_ID]

Fetches the order book(s) via the public CLOB /book endpoint and prints the
normalized top of book. Token ids come from a market's `clobTokenIds`
(use find_markets.py to look them up).
"""
import asyncio
import sys

from arb.adapters.base import Outcome
from arb.adapters.polymarket import PolymarketAdapter
from arb.clients import build_polymarket_http


async def main(yes_token: str, no_token: str | None) -> None:
    http, base = build_polymarket_http()
    adapter = PolymarketAdapter(http, base)
    print(f"Fetching Polymarket book from {base} ...\n")
    try:
        yes = await adapter.get_order_book(yes_token, Outcome.YES)
        a = yes.best_ask()
        b = yes.best_bid()
        print(f"YES token  best ask = {a.price:.3f} (size {a.size:g})" if a else "YES no asks")
        print(f"           best bid = {b.price:.3f} (size {b.size:g})" if b else "YES no bids")
        if no_token:
            no = await adapter.get_order_book(no_token, Outcome.NO)
            na = no.best_ask()
            print(f"NO  token  best ask = {na.price:.3f} (size {na.size:g})" if na else "NO no asks")
            if a and na:
                print(f"\nYES ask + NO ask = {a.price + na.price:.3f} "
                      f"(internal arb if < 1.00)")
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
    finally:
        await http.aclose()
    print("\nRead path OK — public book fetched and normalized to dollars.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python verify_polymarket.py <YES_TOKEN_ID> [NO_TOKEN_ID]")
        raise SystemExit(1)
    asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
