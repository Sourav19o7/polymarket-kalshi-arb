from __future__ import annotations

import time
from typing import Any

import httpx

from arb.adapters.base import Outcome
from arb.models import Level, OrderBook, Order, Side


def normalize_book(raw: dict, timestamp: float) -> OrderBook:
    """Convert a Polymarket CLOB `/book` response into a normalized OrderBook.

    Polymarket prices are already in dollars (0..1) as strings. Each outcome
    (YES / NO) is a SEPARATE token with its own book, and `asks` are directly
    the prices you can BUY that outcome at. asks ascending, bids descending.
    """
    asks = sorted(
        (Level(float(a["price"]), float(a["size"])) for a in raw.get("asks", [])),
        key=lambda l: l.price,
    )
    bids = sorted(
        (Level(float(b["price"]), float(b["size"])) for b in raw.get("bids", [])),
        key=lambda l: l.price,
        reverse=True,
    )
    return OrderBook(bids=tuple(bids), asks=tuple(asks), timestamp=timestamp)


class PolymarketAdapter:
    name = "polymarket"

    def __init__(
        self,
        http: httpx.AsyncClient,
        base_url: str = "https://clob.polymarket.com",
        client: Any = None,            # py-clob-client ClobClient, only for execution
        yes_token: str | None = None,
        no_token: str | None = None,
    ):
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._client = client
        self._yes_token = yes_token
        self._no_token = no_token

    def _token_for(self, order: Order) -> str:
        tok = self._yes_token if order.outcome == "YES" else self._no_token
        if not tok:
            raise ValueError("Adapter not configured with token ids for execution.")
        return tok

    async def get_order_book(self, ref: str, outcome: Outcome) -> OrderBook:
        # `ref` is the token id for the requested outcome (YES or NO token).
        resp = await self._http.get(f"{self._base_url}/book", params={"token_id": ref})
        resp.raise_for_status()
        return normalize_book(resp.json(), timestamp=time.time())

    async def place_order(self, order: Order) -> dict:
        # Heavy import kept lazy so the module loads without py-clob-client.
        from py_clob_client.clob_types import OrderArgs
        from py_clob_client.order_builder.constants import BUY, SELL
        if self._client is None:
            raise ValueError("Polymarket execution requires a py-clob-client client.")
        token_id = self._token_for(order)
        args = OrderArgs(
            price=order.price,
            size=order.size,
            side=BUY if order.side is Side.BUY else SELL,
            token_id=token_id,
        )
        signed = self._client.create_order(args)
        resp = self._client.post_order(signed)
        return {"raw": resp, "filled": float(resp.get("size_matched", 0) or 0)}

    async def get_balances(self) -> dict:
        if self._client is None:
            raise ValueError("Polymarket balances require a py-clob-client client.")
        return self._client.get_balance_allowance()
