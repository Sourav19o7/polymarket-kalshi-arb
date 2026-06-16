"""Cross-platform binary arbitrage engine.

Given ask-ladders for YES and NO on both platforms, find the most profitable
direction and the maximum size at which the marginal matched pair is still
profitable after fees.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from arb.models import Level, Opportunity, Order, Side
from arb.fees import FeeFn


@dataclass
class _Walk:
    qty: float
    cost: float          # sum of leg prices * qty
    fee: float           # total fees across both legs
    avg_yes: float       # quantity-weighted avg fill price of YES leg
    avg_no: float        # quantity-weighted avg fill price of NO leg

    @property
    def net(self) -> float:
        return self.qty * 1.0 - self.cost - self.fee


def _walk_books(
    yes_asks: Sequence[Level],
    no_asks: Sequence[Level],
    yes_fee: FeeFn,
    no_fee: FeeFn,
    min_profit_per_pair: float,
) -> _Walk:
    """Walk two ask-ladders in tandem, taking matched 1:1 contracts while the
    marginal pair clears min_profit_per_pair after marginal (per-contract) fees."""
    yi = ni = 0
    yes_rem = yes_asks[yi].size if yes_asks else 0.0
    no_rem = no_asks[ni].size if no_asks else 0.0

    qty = cost = fee = yes_notional = no_notional = 0.0

    while yi < len(yes_asks) and ni < len(no_asks):
        py = yes_asks[yi].price
        pn = no_asks[ni].price
        marginal = 1.0 - py - pn - yes_fee(py, 1) - no_fee(pn, 1)
        if marginal <= min_profit_per_pair:
            break

        take = min(yes_rem, no_rem)
        qty += take
        cost += take * (py + pn)
        fee += yes_fee(py, take) + no_fee(pn, take)
        yes_notional += take * py
        no_notional += take * pn

        yes_rem -= take
        no_rem -= take
        if yes_rem <= 0:
            yi += 1
            yes_rem = yes_asks[yi].size if yi < len(yes_asks) else 0.0
        if no_rem <= 0:
            ni += 1
            no_rem = no_asks[ni].size if ni < len(no_asks) else 0.0

    avg_yes = yes_notional / qty if qty else 0.0
    avg_no = no_notional / qty if qty else 0.0
    return _Walk(qty, cost, fee, avg_yes, avg_no)


def find_opportunity(
    pair_label: str,
    poly_yes_asks: Sequence[Level],
    poly_no_asks: Sequence[Level],
    kalshi_yes_asks: Sequence[Level],
    kalshi_no_asks: Sequence[Level],
    poly_fee: FeeFn,
    kalshi_fee: FeeFn,
    min_profit_pct: float = 0.0,
) -> Opportunity | None:
    """Return the best Opportunity across both directions, or None.

    Direction A: buy YES on Polymarket + NO on Kalshi.
    Direction B: buy YES on Kalshi + NO on Polymarket.
    """
    min_pair = 0.0  # gate on overall pct below; per-pair gate stays at break-even

    a = _walk_books(poly_yes_asks, kalshi_no_asks, poly_fee, kalshi_fee, min_pair)
    b = _walk_books(kalshi_yes_asks, poly_no_asks, kalshi_fee, poly_fee, min_pair)

    candidates: list[tuple[_Walk, str, str]] = []
    if a.qty > 0:
        candidates.append((a, "polymarket", "kalshi"))  # (walk, yes_platform, no_platform)
    if b.qty > 0:
        candidates.append((b, "kalshi", "polymarket"))
    if not candidates:
        return None

    walk, yes_platform, no_platform = max(candidates, key=lambda c: c[0].net)
    if walk.net <= 0 or walk.cost <= 0:
        return None

    net_pct = walk.net / walk.cost * 100
    if net_pct < min_profit_pct:
        return None

    legs = (
        Order(platform=yes_platform, outcome="YES", side=Side.BUY,
              price=walk.avg_yes, size=walk.qty),
        Order(platform=no_platform, outcome="NO", side=Side.BUY,
              price=walk.avg_no, size=walk.qty),
    )
    return Opportunity(
        pair_label=pair_label,
        legs=legs,
        max_size=walk.qty,
        net_profit=walk.net,
        net_profit_pct=net_pct,
    )
