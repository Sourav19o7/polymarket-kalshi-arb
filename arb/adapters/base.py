from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable

from arb.models import OrderBook, Order


class Outcome(str, Enum):
    YES = "YES"
    NO = "NO"


@runtime_checkable
class Exchange(Protocol):
    name: str

    async def get_order_book(self, ref: str, outcome: Outcome) -> OrderBook:
        """Return a normalized OrderBook (prices in dollars) for the given
        market reference and outcome. `asks` are prices you can BUY at now."""
        ...

    async def place_order(self, order: Order) -> dict:
        """Submit an order; return a result dict including a fill quantity."""
        ...

    async def get_balances(self) -> dict:
        ...
