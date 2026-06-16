from __future__ import annotations

import time

import httpx

from arb.adapters.base import Outcome
from arb.models import Level, OrderBook, Order, Side


def normalize_book(raw: dict, outcome: Outcome, timestamp: float) -> OrderBook:
    """Convert a Kalshi orderbook dict into a normalized buyable OrderBook.

    Kalshi returns `yes` and `no` arrays of [price_cents, size] resting BIDS.
    The price to BUY a YES contract equals (1 - best NO bid) in dollars, so the
    buyable YES asks are derived from the opposite side's resting bids.
    """
    opp = raw.get("no" if outcome is Outcome.YES else "yes", []) or []
    asks = sorted(
        (Level(round(1.0 - cents / 100.0, 4), float(size)) for cents, size in opp),
        key=lambda l: l.price,
    )
    same = raw.get("yes" if outcome is Outcome.YES else "no", []) or []
    bids = sorted(
        (Level(cents / 100.0, float(size)) for cents, size in same),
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
        raw = resp.json().get("orderbook", {})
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
