"""Helpers to find candidate markets on each platform when building pairs.yaml.

Both searches filter client-side by substring (neither API offers great
free-text search). Use to locate the same real-world event on both platforms,
then hand-verify resolution equivalence before adding it to pairs.yaml.

CLI:  python -m arb.discovery "<query>"
"""
from __future__ import annotations

import asyncio
import json
import sys

import httpx

from arb.clients import build_kalshi_http, build_polymarket_http


async def search_polymarket(query: str, scan: int = 500) -> list[dict]:
    q = query.lower()
    http, _ = build_polymarket_http()
    out: list[dict] = []
    try:
        r = await http.get(
            "https://gamma-api.polymarket.com/markets",
            params={"closed": "false", "active": "true", "limit": scan,
                    "order": "volumeNum", "ascending": "false"},
        )
        r.raise_for_status()
        for m in r.json():
            question = m.get("question") or ""
            if q not in question.lower():
                continue
            try:
                yes_tok, no_tok = json.loads(m.get("clobTokenIds") or "[]")
            except (ValueError, TypeError):
                continue
            out.append({
                "question": question,
                "slug": m.get("slug"),
                "yes_token": yes_tok,
                "no_token": no_tok,
                "prices": m.get("outcomePrices"),
                "volume": m.get("volumeNum"),
            })
    finally:
        await http.aclose()
    return out[:15]


async def search_kalshi(query: str, pages: int = 6) -> list[dict]:
    q = query.lower()
    http, base = build_kalshi_http()
    out: list[dict] = []
    cursor = None
    try:
        for _ in range(pages):
            params = {"limit": 200, "status": "open"}
            if cursor:
                params["cursor"] = cursor
            r = await http.get(f"{base}/trade-api/v2/markets", params=params)
            r.raise_for_status()
            d = r.json()
            for m in d.get("markets", []):
                title = m.get("title") or ""
                if q in title.lower() or q in (m.get("ticker") or "").lower():
                    out.append({
                        "ticker": m.get("ticker"),
                        "title": title,
                        "yes_ask": m.get("yes_ask_dollars"),
                        "no_ask": m.get("no_ask_dollars"),
                    })
            cursor = d.get("cursor")
            if not cursor:
                break
    finally:
        await http.aclose()
    return out[:15]


async def _main(query: str) -> None:
    poly, kalshi = await asyncio.gather(
        search_polymarket(query), search_kalshi(query)
    )
    print(f"\n=== POLYMARKET matches for '{query}' ({len(poly)}) ===")
    for m in poly:
        print(f"\n• {m['question']}")
        print(f"    slug: {m['slug']}  | prices {m['prices']}  | vol {m['volume']}")
        print(f"    yes_token: {m['yes_token']}")
        print(f"    no_token:  {m['no_token']}")
    print(f"\n=== KALSHI matches for '{query}' ({len(kalshi)}) ===")
    for m in kalshi:
        print(f"\n• {m['title']}")
        print(f"    ticker: {m['ticker']}  | yes_ask {m['yes_ask']}  no_ask {m['no_ask']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python -m arb.discovery "<query>"')
        raise SystemExit(1)
    asyncio.run(_main(" ".join(sys.argv[1:])))
