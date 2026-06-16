"""Per-platform fee functions. Signature: FeeFn(price_dollars, qty) -> dollars."""
from __future__ import annotations

import math
from typing import Protocol


class FeeFn(Protocol):
    def __call__(self, price: float, qty: float) -> float: ...


def _ceil_to_cent(amount: float) -> float:
    return math.ceil(amount * 100 - 1e-9) / 100


def zero_fee(price: float, qty: float) -> float:
    return 0.0


def kalshi_fee(price: float, qty: float) -> float:
    """Kalshi trading fee ~ ceil_to_cent(0.07 * qty * price * (1 - price)).

    Verify the 0.07 coefficient against the current Kalshi fee schedule
    before live trading; it is centralized here for easy update.
    """
    raw = 0.07 * qty * price * (1.0 - price)
    return _ceil_to_cent(raw)


def polymarket_fee(price: float, qty: float) -> float:
    """Polymarket trading fee is ~0 in v1. Polygon gas tracked elsewhere."""
    return 0.0
