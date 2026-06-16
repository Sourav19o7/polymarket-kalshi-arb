from __future__ import annotations

import yaml

from arb.models import MarketPair

_REQUIRED = ("label", "poly_yes_token", "poly_no_token", "kalshi_ticker")


def load_pairs(path: str) -> list[MarketPair]:
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    entries = data.get("pairs") or []
    pairs: list[MarketPair] = []
    for entry in entries:
        for key in _REQUIRED:
            if key not in entry:
                raise KeyError(f"pair entry missing required field: {key}")
        pairs.append(
            MarketPair(
                label=entry["label"],
                poly_yes_token=entry["poly_yes_token"],
                poly_no_token=entry["poly_no_token"],
                kalshi_ticker=entry["kalshi_ticker"],
                resolution_notes=entry.get("resolution_notes", ""),
            )
        )
    return pairs
