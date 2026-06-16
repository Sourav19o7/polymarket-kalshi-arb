from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    poll_interval_seconds: int
    min_profit_pct: float
    max_capital_per_trade: float
    stale_data_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "3")),
            min_profit_pct=float(os.getenv("MIN_PROFIT_PCT", "1.0")),
            max_capital_per_trade=float(os.getenv("MAX_CAPITAL_PER_TRADE", "200")),
            stale_data_seconds=int(os.getenv("STALE_DATA_SECONDS", "10")),
        )
