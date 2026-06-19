from __future__ import annotations

import time

import httpx

from arb.adapters.base import Outcome
from arb.models import Level, OrderBook, Order, Side


def normalize_book(raw: dict, outcome: Outcome, timestamp: float) -> OrderBook:
    """Convert a Kalshi orderbook dict into a normalized buyable OrderBook.

    Current Kalshi API (`orderbook_fp`) returns `yes_dollars` and `no_dollars`
    arrays of [price_dollars, size] resting BIDS (prices are dollar strings,
    NOT cents). For backward-compat we also accept the legacy `yes`/`no` arrays.

    To BUY a YES contract you match against a resting NO bid, so the buyable YES
    ask price equals (1 - best NO bid). Buyable asks for an outcome are therefore
    derived from the opposite side's resting bids; same-side bids stay as bids.
    """
    def rows(dollars_key: str, legacy_key: str, legacy_cents: bool):
        if raw.get(dollars_key) is not None:
            return [(float(p), float(s)) for p, s in raw[dollars_key]]
        legacy = raw.get(legacy_key) or []
        div = 100.0 if legacy_cents else 1.0
        return [(float(p) / div, float(s)) for p, s in legacy]

    if outcome is Outcome.YES:
        opp = rows("no_dollars", "no", legacy_cents=True)
        same = rows("yes_dollars", "yes", legacy_cents=True)
    else:
        opp = rows("yes_dollars", "yes", legacy_cents=True)
        same = rows("no_dollars", "no", legacy_cents=True)

    asks = sorted(
        (Level(round(1.0 - price, 4), size) for price, size in opp),
        key=lambda l: l.price,
    )
    bids = sorted(
        (Level(price, size) for price, size in same),
        key=lambda l: l.price,
        reverse=True,
    )
    return OrderBook(bids=tuple(bids), asks=tuple(asks), timestamp=timestamp)


class KalshiAdapter:
    name = "kalshi"

    def __init__(self, http: httpx.AsyncClient, base_url: str, ticker: str | None = None):
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._ticker = ticker

    async def get_order_book(self, ref: str, outcome: Outcome) -> OrderBook:
        # `ref` is the Kalshi market ticker.
        resp = await self._http.get(
            f"{self._base_url}/trade-api/v2/markets/{ref}/orderbook"
        )
        resp.raise_for_status()
        payload = resp.json()
        raw = payload.get("orderbook_fp") or payload.get("orderbook") or {}
        return normalize_book(raw, outcome, timestamp=time.time())

    async def place_order(self, order: Order) -> dict:
        cents = round(order.price * 100)
        body = {
            "ticker": self._ticker,
            "action": "buy" if order.side is Side.BUY else "sell",
            "side": "yes" if order.outcome == "YES" else "no",
            "count": int(order.size),
            "type": "limit",
            "yes_price": cents if order.outcome == "YES" else None,
            "no_price": cents if order.outcome == "NO" else None,
        }
        body = {k: v for k, v in body.items() if v is not None}
        resp = await self._http.post(
            f"{self._base_url}/trade-api/v2/portfolio/orders", json=body
        )
        resp.raise_for_status()
        data = resp.json()
        return {"raw": data, "filled": float(data.get("order", {}).get("count", 0))}

    async def get_balances(self) -> dict:
        resp = await self._http.get(f"{self._base_url}/trade-api/v2/portfolio/balance")
        resp.raise_for_status()
        return resp.json()
