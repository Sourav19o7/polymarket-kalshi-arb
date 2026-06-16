from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from arb.adapters.base import Exchange, Outcome
from arb.engine import find_opportunity
from arb.fees import FeeFn
from arb.models import MarketPair, Opportunity


@dataclass
class PairState:
    pair: MarketPair
    opportunity: Opportunity | None = None
    error: str | None = None
    updated_at: float = 0.0
    stale: bool = False


class Monitor:
    def __init__(
        self,
        pairs: list[MarketPair],
        poly: Exchange,
        kalshi: Exchange,
        poly_fee: FeeFn,
        kalshi_fee: FeeFn,
        min_profit_pct: float,
        stale_seconds: int,
    ):
        self._pairs = pairs
        self._poly = poly
        self._kalshi = kalshi
        self._poly_fee = poly_fee
        self._kalshi_fee = kalshi_fee
        self._min_profit_pct = min_profit_pct
        self._stale_seconds = stale_seconds
        self.state: dict[str, PairState] = {p.label: PairState(p) for p in pairs}

    async def _scan_pair(self, pair: MarketPair) -> None:
        st = self.state[pair.label]
        try:
            poly_yes, poly_no, k_yes, k_no = await asyncio.gather(
                self._poly.get_order_book(pair.poly_yes_token, Outcome.YES),
                self._poly.get_order_book(pair.poly_no_token, Outcome.NO),
                self._kalshi.get_order_book(pair.kalshi_ticker, Outcome.YES),
                self._kalshi.get_order_book(pair.kalshi_ticker, Outcome.NO),
            )
        except Exception as exc:  # mark stale, do not crash the loop
            st.error = f"{type(exc).__name__}: {exc}"
            st.opportunity = None
            st.stale = True
            return

        now = time.time()
        oldest = min(b.timestamp for b in (poly_yes, poly_no, k_yes, k_no))
        st.stale = (now - oldest) > self._stale_seconds
        st.error = None
        st.updated_at = now
        st.opportunity = find_opportunity(
            pair_label=pair.label,
            poly_yes_asks=list(poly_yes.asks),
            poly_no_asks=list(poly_no.asks),
            kalshi_yes_asks=list(k_yes.asks),
            kalshi_no_asks=list(k_no.asks),
            poly_fee=self._poly_fee,
            kalshi_fee=self._kalshi_fee,
            min_profit_pct=self._min_profit_pct,
        )

    async def scan_once(self) -> None:
        await asyncio.gather(*(self._scan_pair(p) for p in self._pairs))

    async def run(self, interval: float) -> None:
        while True:
            await self.scan_once()
            await asyncio.sleep(interval)
