from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from arb.adapters.base import Exchange
from arb.models import Opportunity, Order, Side


@dataclass
class ExecutionResult:
    success: bool
    aborted: bool = False
    fills: tuple[dict, ...] = ()
    exposed_leg: Order | None = None      # a leg that filled while the other failed
    unwind_order: Order | None = None     # suggested order to flatten exposure
    message: str = ""


class Executor:
    def __init__(
        self,
        exchanges: dict[str, Exchange],
        revalidate: Callable[[], Opportunity | None],
    ):
        self._exchanges = exchanges
        self._revalidate = revalidate

    async def execute(self, opp: Opportunity) -> ExecutionResult:
        # 1. Slippage guard: re-check the edge still exists at confirm time.
        fresh = self._revalidate()
        if fresh is None or fresh.net_profit <= 0:
            return ExecutionResult(success=False, aborted=True,
                                   message="Edge vanished at confirm; aborted.")

        # 2. Order legs least-liquid first (smallest size = hardest to fill).
        legs = sorted(opp.legs, key=lambda o: o.size)
        first, second = legs[0], legs[1]

        fills: list[dict] = []
        # 3. Submit first (less-liquid) leg.
        try:
            fills.append(await self._exchanges[first.platform].place_order(first))
        except Exception as exc:
            return ExecutionResult(success=False,
                                   message=f"First leg failed, no exposure: {exc}")

        # 4. Submit second leg; if it fails we are exposed on `first`.
        try:
            fills.append(await self._exchanges[second.platform].place_order(second))
        except Exception as exc:
            return ExecutionResult(
                success=False,
                fills=tuple(fills),
                exposed_leg=first,
                unwind_order=_flatten(first),
                message=f"SECOND LEG FAILED — EXPOSED on {first.platform} "
                        f"{first.outcome}. Unwind suggested. ({exc})",
            )

        return ExecutionResult(success=True, fills=tuple(fills),
                               message="Both legs filled.")


def _flatten(order: Order) -> Order:
    """Opposite-side order to flatten an exposed long position."""
    return Order(
        platform=order.platform,
        outcome=order.outcome,
        side=Side.SELL if order.side is Side.BUY else Side.BUY,
        price=order.price,
        size=order.size,
    )
