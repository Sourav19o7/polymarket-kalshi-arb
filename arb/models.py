from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True)
class Level:
    """One price level. price in dollars (0..1); size in contracts."""
    price: float
    size: float


@dataclass(frozen=True)
class OrderBook:
    """Normalized book. bids sorted desc by price; asks sorted asc by price."""
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    timestamp: float  # epoch seconds when fetched

    def best_ask(self) -> Level | None:
        return self.asks[0] if self.asks else None

    def best_bid(self) -> Level | None:
        return self.bids[0] if self.bids else None


@dataclass(frozen=True)
class MarketPair:
    label: str
    poly_yes_token: str
    poly_no_token: str
    kalshi_ticker: str
    resolution_notes: str = ""


@dataclass(frozen=True)
class Order:
    platform: str           # "polymarket" | "kalshi"
    outcome: str            # "YES" | "NO"
    side: Side
    price: float            # dollars
    size: float             # contracts


@dataclass(frozen=True)
class Opportunity:
    pair_label: str
    legs: tuple[Order, ...]     # the two orders to place
    max_size: float             # matched contracts
    net_profit: float           # dollars, after fees
    net_profit_pct: float       # net_profit / cost * 100
