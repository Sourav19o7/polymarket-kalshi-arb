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
    """Search Polymarket via Gamma. Scans several orderings (volume buries some
    categories like crypto) and dedups by slug."""
    q = query.lower()
    http, _ = build_polymarket_http()
    out: dict[str, dict] = {}
    try:
        async def fetch(order: str):
            r = await http.get(
                "https://gamma-api.polymarket.com/markets",
                params={"closed": "false", "active": "true", "limit": scan,
                        "order": order, "ascending": "false"},
            )
            r.raise_for_status()
            return r.json()

        pages = await asyncio.gather(
            *(fetch(o) for o in ("volume24hr", "liquidityNum", "volumeNum"))
        )
        for markets in pages:
            for m in markets:
                question = m.get("question") or ""
                slug = m.get("slug") or question
                if q not in question.lower() or slug in out:
                    continue
                try:
                    yes_tok, no_tok = json.loads(m.get("clobTokenIds") or "[]")
                except (ValueError, TypeError):
                    continue
                out[slug] = {
                    "question": question,
                    "slug": slug,
                    "yes_token": yes_tok,
                    "no_token": no_tok,
                    "prices": m.get("outcomePrices"),
                    "volume": m.get("volumeNum"),
                }
    finally:
        await http.aclose()
    return list(out.values())[:15]


# Common topics → Kalshi series tickers, for instant direct lookup. The generic
# /events scan still runs as a fallback for anything not listed here.
SERIES_HINTS: dict[str, list[str]] = {
    "bitcoin": ["KXBTC", "KXBTCD", "KXBTCMAXY"],
    "btc": ["KXBTC", "KXBTCD"],
    "ethereum": ["KXETH", "KXETHD"],
    "eth": ["KXETH", "KXETHD"],
    "fed": ["KXFED", "KXFEDDECISION"],
    "interest rate": ["KXFED", "KXFEDDECISION"],
    "rate cut": ["KXFEDDECISION"],
    "nasdaq": ["KXNASDAQ100U"],
    "s&p": ["KXINXU"],
    "sp500": ["KXINXU"],
}


async def _kalshi_series(http, base, series: str) -> dict | None:
    """Fetch one series' open markets directly (fast path)."""
    mr = await http.get(f"{base}/trade-api/v2/markets",
                        params={"series_ticker": series, "limit": 50, "status": "open"})
    if mr.status_code != 200:
        return None
    markets = mr.json().get("markets", [])
    if not markets:
        return None
    return {
        "event_ticker": markets[0].get("event_ticker", series),
        "title": f"[series {series}] {markets[0].get('title','')}",
        "series": series,
        "settlement_sources": None,
        "markets": [{
            "ticker": m.get("ticker"),
            "sub_title": m.get("yes_sub_title") or m.get("title"),
            "yes_ask": m.get("yes_ask_dollars"),
            "no_ask": m.get("no_ask_dollars"),
        } for m in markets],
    }


async def search_kalshi(query: str, pages: int = 30, max_results: int = 12) -> list[dict]:
    """Search Kalshi via the /events endpoint, in two fast passes.

    The default /markets listing only surfaces auto-generated parlay series; the
    /events endpoint exposes the real flagship markets (Fed, crypto, indices,
    politics, ...). The /events listing ignores a category filter and is
    dominated by Elections, so we page reasonably deep — but pass 1 fetches
    WITHOUT nested markets (light + fast) to find matching events, then pass 2
    fetches markets only for those few matches. Each result includes the event's
    settlement sources (key for verifying resolution equivalence)."""
    q = query.lower()
    http, base = build_kalshi_http()
    out: list[dict] = []
    cursor = None
    try:
        # Fast path: if the query maps to known series, fetch them directly.
        hint_series: list[str] = []
        for key, series in SERIES_HINTS.items():
            if key in q:
                hint_series.extend(series)
        if hint_series:
            results = await asyncio.gather(
                *(_kalshi_series(http, base, s) for s in dict.fromkeys(hint_series))
            )
            out.extend(r for r in results if r)
            if out:
                return out[:max_results]

        # Pass 1: light scan for matching events.
        matched: list[dict] = []
        for _ in range(pages):
            params = {"limit": 200, "status": "open"}
            if cursor:
                params["cursor"] = cursor
            r = await http.get(f"{base}/trade-api/v2/events", params=params)
            r.raise_for_status()
            d = r.json()
            for e in d.get("events", []):
                hay = " ".join([
                    e.get("title") or "", e.get("sub_title") or "",
                    e.get("category") or "", e.get("series_ticker") or "",
                    e.get("event_ticker") or "",
                ]).lower()
                if q in hay:
                    matched.append(e)
            cursor = d.get("cursor")
            if not cursor or len(matched) >= max_results:
                break

        # Pass 2: fetch markets for each matched event only.
        for e in matched[:max_results]:
            mr = await http.get(
                f"{base}/trade-api/v2/markets",
                params={"event_ticker": e.get("event_ticker"), "limit": 50,
                        "status": "open"},
            )
            markets = [{
                "ticker": m.get("ticker"),
                "sub_title": m.get("yes_sub_title") or m.get("title"),
                "yes_ask": m.get("yes_ask_dollars"),
                "no_ask": m.get("no_ask_dollars"),
            } for m in (mr.json().get("markets", []) if mr.status_code == 200 else [])]
            out.append({
                "event_ticker": e.get("event_ticker"),
                "title": e.get("title"),
                "series": e.get("series_ticker"),
                "settlement_sources": e.get("settlement_sources"),
                "markets": markets,
            })
    finally:
        await http.aclose()
    return out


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
    for e in kalshi:
        print(f"\n• {e['title']}  [{e['series']}]")
        if e.get("settlement_sources"):
            srcs = ", ".join(
                s.get("name", "") if isinstance(s, dict) else str(s)
                for s in e["settlement_sources"]
            )
            print(f"    settles via: {srcs}")
        for mk in e["markets"][:8]:
            print(f"    {mk['ticker']}  ({mk['sub_title']})  "
                  f"yes_ask {mk['yes_ask']}  no_ask {mk['no_ask']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python -m arb.discovery "<query>"')
        raise SystemExit(1)
    asyncio.run(_main(" ".join(sys.argv[1:])))
