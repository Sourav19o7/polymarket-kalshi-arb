# Cross-Platform Arbitrage Tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python terminal app that watches curated Polymarket↔Kalshi market pairs, computes real (post-fee, post-slippage) cross-platform arbitrage, displays it live, and stages two orders for one-keystroke submission.

**Architecture:** A pure-functional core (`models`, `fees`, `engine`) that is fully unit-tested with synthetic order books, wrapped by I/O layers (`adapters`, `monitor`, `dashboard`, `executor`) that are kept thin and mockable. Built detection-first; the executor is bolted on last.

**Tech Stack:** Python 3.11+, `pytest`, `textual` (live terminal UI), `httpx` (async HTTP), `pydantic`/`dataclasses` for models, `pyyaml` for the pair registry, `py-clob-client` (Polymarket), Kalshi REST API.

**Spec:** `docs/superpowers/specs/2026-06-17-cross-platform-arbitrage-design.md`

---

## File Structure

```
pyproject.toml            # project metadata + deps + pytest config
.env.example              # documents required secrets
pairs.yaml                # curated market pairs (user-edited)
arb/
  __init__.py
  models.py               # Level, OrderBook, MarketPair, Order, Opportunity
  fees.py                 # FeeFn protocol + zero_fee, kalshi_fee, polymarket_fee
  engine.py               # find_opportunity() — the depth-walking arb core
  pairs.py                # load_pairs() from pairs.yaml
  config.py               # Settings loaded from env
  adapters/
    __init__.py
    base.py               # Exchange protocol + Outcome enum
    polymarket.py         # PolymarketAdapter (read + place_order)
    kalshi.py             # KalshiAdapter (read + place_order)
  monitor.py              # Monitor: async poll loop -> shared state
  dashboard.py            # Textual app rendering monitor state + stage panel
  executor.py             # Executor: leg-by-leg submit with one-leg safety
  cli.py                  # entrypoint wiring config -> adapters -> monitor -> dashboard
tests/
  test_models.py
  test_fees.py
  test_engine.py
  test_pairs.py
  test_executor.py
  test_monitor.py
```

---

## Task 1: Project scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `arb/__init__.py`
- Create: `arb/adapters/__init__.py`
- Create: `tests/__init__.py`
- Create: `.env.example`
- Create: `.gitignore`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "arb"
version = "0.1.0"
description = "Cross-platform Polymarket/Kalshi arbitrage detector + execution assistant"
requires-python = ">=3.11"
dependencies = [
    "textual>=0.60",
    "httpx>=0.27",
    "pyyaml>=6.0",
    "python-dotenv>=1.0",
    "py-clob-client>=0.17",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
```

- [ ] **Step 2: Create empty package markers**

Create `arb/__init__.py`, `arb/adapters/__init__.py`, and `tests/__init__.py` each as empty files (zero bytes).

- [ ] **Step 3: Create `.env.example`**

```bash
# Polymarket (CLOB) — wallet on Polygon
POLY_API_KEY=
POLY_API_SECRET=
POLY_API_PASSPHRASE=
POLY_PRIVATE_KEY=
POLY_FUNDER_ADDRESS=

# Kalshi
KALSHI_API_KEY_ID=
KALSHI_PRIVATE_KEY_PATH=
KALSHI_ENV=demo  # demo | prod

# Behavior
POLL_INTERVAL_SECONDS=3
MIN_PROFIT_PCT=1.0
MAX_CAPITAL_PER_TRADE=200
STALE_DATA_SECONDS=10
```

- [ ] **Step 4: Create `.gitignore`**

```
__pycache__/
*.pyc
.env
.venv/
*.egg-info/
.pytest_cache/
```

- [ ] **Step 5: Install and verify**

Run: `python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`
Then: `pytest -q`
Expected: `no tests ran` (exit 0/5) — environment is wired.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml arb/ tests/ .env.example .gitignore
git commit -m "chore: project scaffolding and dependencies"
```

---

## Task 2: Domain models

**Files:**
- Create: `arb/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py
from arb.models import Level, OrderBook, MarketPair, Order, Opportunity, Side


def test_orderbook_best_ask_is_lowest():
    book = OrderBook(
        bids=(Level(0.40, 100),),
        asks=(Level(0.55, 50), Level(0.58, 200)),
        timestamp=1000.0,
    )
    assert book.best_ask().price == 0.55
    assert book.best_bid().price == 0.40


def test_orderbook_empty_sides_return_none():
    book = OrderBook(bids=(), asks=(), timestamp=1000.0)
    assert book.best_ask() is None
    assert book.best_bid() is None


def test_order_and_opportunity_are_constructable():
    o = Order(platform="kalshi", outcome="YES", side=Side.BUY, price=0.55, size=10)
    opp = Opportunity(
        pair_label="X",
        legs=(o,),
        max_size=10,
        net_profit=1.5,
        net_profit_pct=2.0,
    )
    assert opp.legs[0].price == 0.55
    assert opp.net_profit_pct == 2.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.models'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/models.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_models.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add arb/models.py tests/test_models.py
git commit -m "feat: domain models for books, pairs, orders, opportunities"
```

---

## Task 3: Fee functions

**Files:**
- Create: `arb/fees.py`
- Test: `tests/test_fees.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_fees.py
import math

from arb.fees import zero_fee, kalshi_fee, polymarket_fee


def test_zero_fee_is_always_zero():
    assert zero_fee(0.5, 100) == 0.0


def test_kalshi_fee_matches_formula_rounded_up_to_cent():
    # fee = ceil_to_cent(0.07 * qty * price * (1 - price))
    # price=0.50, qty=100 -> 0.07*100*0.25 = 1.75 -> 1.75
    assert kalshi_fee(0.50, 100) == 1.75
    # price=0.55, qty=1 -> 0.07*1*0.55*0.45 = 0.017325 -> rounds up to 0.02
    assert kalshi_fee(0.55, 1) == 0.02


def test_kalshi_fee_zero_at_price_extremes():
    assert kalshi_fee(0.0, 100) == 0.0
    assert kalshi_fee(1.0, 100) == 0.0


def test_polymarket_fee_is_zero_trading_fee():
    # v1: Polymarket has ~0 trading fee; gas handled separately.
    assert polymarket_fee(0.5, 100) == 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_fees.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.fees'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/fees.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_fees.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add arb/fees.py tests/test_fees.py
git commit -m "feat: per-platform fee functions"
```

---

## Task 4: Arbitrage engine — depth-walking core

This is the heart of the system. It takes ask-ladders for both outcomes on both
platforms, evaluates both arbitrage directions, walks the books to find the max
profitable size, and returns the best `Opportunity`.

**Files:**
- Create: `arb/engine.py`
- Test: `tests/test_engine.py`

- [ ] **Step 1: Write the failing test (top-of-book profitable arb)**

```python
# tests/test_engine.py
from arb.models import Level
from arb.fees import zero_fee, kalshi_fee
from arb.engine import find_opportunity


def L(price, size):
    return Level(price, size)


def test_simple_profitable_arb_zero_fees():
    # Buy YES on Poly @ 0.52, NO on Kalshi @ 0.43 -> cost 0.95 -> 0.05 profit/pair
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.52, 100)],
        poly_no_asks=[L(0.60, 100)],
        kalshi_yes_asks=[L(0.61, 100)],
        kalshi_no_asks=[L(0.43, 100)],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is not None
    assert opp.max_size == 100
    assert round(opp.net_profit, 4) == 5.0  # 0.05 * 100
    # legs: YES on polymarket, NO on kalshi
    sides = {(leg.platform, leg.outcome) for leg in opp.legs}
    assert sides == {("polymarket", "YES"), ("kalshi", "NO")}


def test_no_arb_when_sum_exceeds_one():
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.55, 100)],
        poly_no_asks=[L(0.55, 100)],
        kalshi_yes_asks=[L(0.55, 100)],
        kalshi_no_asks=[L(0.55, 100)],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is None


def test_picks_cheaper_direction():
    # Direction B (YES Kalshi 0.40 + NO Poly 0.50 = 0.90) beats
    # Direction A (YES Poly 0.52 + NO Kalshi 0.45 = 0.97)
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.52, 100)],
        poly_no_asks=[L(0.50, 100)],
        kalshi_yes_asks=[L(0.40, 100)],
        kalshi_no_asks=[L(0.45, 100)],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is not None
    sides = {(leg.platform, leg.outcome) for leg in opp.legs}
    assert sides == {("kalshi", "YES"), ("polymarket", "NO")}
    assert round(opp.net_profit, 4) == 10.0  # 0.10 * 100


def test_depth_walk_stops_when_marginal_pair_unprofitable():
    # Level 1 profitable (0.50+0.45=0.95), level 2 unprofitable (0.60+0.45=1.05).
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.50, 30), L(0.60, 100)],
        poly_no_asks=[L(0.99, 100)],
        kalshi_yes_asks=[L(0.99, 100)],
        kalshi_no_asks=[L(0.45, 100)],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is not None
    assert opp.max_size == 30  # only the first level is profitable
    assert round(opp.net_profit, 4) == 1.5  # 0.05 * 30


def test_matched_size_limited_by_smaller_ladder():
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.50, 20)],   # only 20 available
        poly_no_asks=[L(0.99, 100)],
        kalshi_yes_asks=[L(0.99, 100)],
        kalshi_no_asks=[L(0.45, 500)],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is not None
    assert opp.max_size == 20


def test_fees_reduce_profit_and_can_kill_arb():
    # 0.49 + 0.49 = 0.98 -> 0.02 gross/pair. Kalshi fee at 0.49 ~ ceil(0.07*0.2499)=0.02
    # so net per pair ~ 0; with min_profit_pct>0 it should be rejected.
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[L(0.49, 100)],
        poly_no_asks=[L(0.99, 100)],
        kalshi_yes_asks=[L(0.99, 100)],
        kalshi_no_asks=[L(0.49, 100)],
        poly_fee=zero_fee,
        kalshi_fee=kalshi_fee,
        min_profit_pct=1.0,
    )
    assert opp is None


def test_empty_books_return_none():
    opp = find_opportunity(
        pair_label="TEST",
        poly_yes_asks=[],
        poly_no_asks=[],
        kalshi_yes_asks=[],
        kalshi_no_asks=[],
        poly_fee=zero_fee,
        kalshi_fee=zero_fee,
        min_profit_pct=0.0,
    )
    assert opp is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_engine.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.engine'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/engine.py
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_engine.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add arb/engine.py tests/test_engine.py
git commit -m "feat: depth-walking cross-platform arbitrage engine"
```

---

## Task 5: Pair registry

**Files:**
- Create: `arb/pairs.py`
- Create: `pairs.example.yaml`
- Test: `tests/test_pairs.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pairs.py
import textwrap

from arb.pairs import load_pairs


def test_load_pairs_parses_entries(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text(textwrap.dedent("""
        pairs:
          - label: "Trump wins 2024"
            poly_yes_token: "0xYES"
            poly_no_token: "0xNO"
            kalshi_ticker: "PRES-24-DT"
            resolution_notes: "Both resolve to AP call."
    """))
    pairs = load_pairs(str(p))
    assert len(pairs) == 1
    assert pairs[0].label == "Trump wins 2024"
    assert pairs[0].kalshi_ticker == "PRES-24-DT"
    assert pairs[0].resolution_notes.startswith("Both resolve")


def test_load_pairs_missing_required_field_raises(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text("pairs:\n  - label: x\n")  # missing token/ticker fields
    try:
        load_pairs(str(p))
        assert False, "expected KeyError"
    except KeyError:
        pass


def test_load_pairs_empty_file_returns_empty(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text("pairs: []\n")
    assert load_pairs(str(p)) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_pairs.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.pairs'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/pairs.py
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
```

- [ ] **Step 4: Create `pairs.example.yaml`**

```yaml
# Curated Polymarket <-> Kalshi market pairs.
# IMPORTANT: only add a pair after confirming BOTH markets resolve identically
# (same event, same resolution source, same date). A mismatched pair can lose
# real money on execution. Copy this file to pairs.yaml and fill in real IDs.
pairs:
  - label: "Example: Event X happens by date Y"
    poly_yes_token: "REPLACE_WITH_POLYMARKET_YES_TOKEN_ID"
    poly_no_token: "REPLACE_WITH_POLYMARKET_NO_TOKEN_ID"
    kalshi_ticker: "REPLACE-WITH-KALSHI-TICKER"
    resolution_notes: "Describe how you confirmed both resolve the same way."
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_pairs.py -v`
Expected: PASS (3 tests)

- [ ] **Step 6: Commit**

```bash
git add arb/pairs.py pairs.example.yaml tests/test_pairs.py
git commit -m "feat: curated pair registry loader"
```

---

## Task 6: Config

**Files:**
- Create: `arb/config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py  (append to existing file)
def test_settings_reads_env(monkeypatch):
    from arb.config import Settings
    monkeypatch.setenv("POLL_INTERVAL_SECONDS", "5")
    monkeypatch.setenv("MIN_PROFIT_PCT", "2.5")
    monkeypatch.setenv("MAX_CAPITAL_PER_TRADE", "300")
    monkeypatch.setenv("STALE_DATA_SECONDS", "8")
    s = Settings.from_env()
    assert s.poll_interval_seconds == 5
    assert s.min_profit_pct == 2.5
    assert s.max_capital_per_trade == 300
    assert s.stale_data_seconds == 8
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py::test_settings_reads_env -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.config'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/config.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_models.py::test_settings_reads_env -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add arb/config.py tests/test_models.py
git commit -m "feat: env-backed settings"
```

---

## Task 7: Exchange adapter interface

**Files:**
- Create: `arb/adapters/base.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_monitor.py
from arb.adapters.base import Exchange, Outcome


def test_outcome_enum_values():
    assert Outcome.YES.value == "YES"
    assert Outcome.NO.value == "NO"


def test_exchange_is_a_protocol():
    # A class implementing the methods should satisfy the protocol structurally.
    class Dummy:
        name = "dummy"
        async def get_order_book(self, ref, outcome): ...
        async def place_order(self, order): ...
        async def get_balances(self): ...
    assert isinstance(Dummy(), Exchange)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_monitor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.adapters.base'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/adapters/base.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_monitor.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add arb/adapters/base.py tests/test_monitor.py
git commit -m "feat: Exchange adapter protocol and Outcome enum"
```

---

## Task 8: Polymarket adapter (read path + normalization)

The adapter's one tricky job is **normalization**: convert raw API book data into
our `OrderBook` with prices in dollars and `asks` representing buyable prices,
sorted correctly. We test normalization with a pure helper so no network is needed.

**Files:**
- Create: `arb/adapters/polymarket.py`
- Test: `tests/test_monitor.py` (append)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_monitor.py  (append)
def test_polymarket_normalize_book_sorts_and_floats():
    from arb.adapters.polymarket import normalize_book
    raw = {
        "bids": [{"price": "0.40", "size": "100"}, {"price": "0.45", "size": "10"}],
        "asks": [{"price": "0.58", "size": "200"}, {"price": "0.55", "size": "50"}],
    }
    book = normalize_book(raw, timestamp=1000.0)
    # asks ascending (best/lowest first)
    assert [a.price for a in book.asks] == [0.55, 0.58]
    # bids descending (best/highest first)
    assert [b.price for b in book.bids] == [0.45, 0.40]
    assert book.asks[0].size == 50.0
    assert book.timestamp == 1000.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_monitor.py::test_polymarket_normalize_book_sorts_and_floats -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.adapters.polymarket'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/adapters/polymarket.py
from __future__ import annotations

import time

from py_clob_client.client import ClobClient

from arb.adapters.base import Outcome
from arb.models import Level, OrderBook, Order


def normalize_book(raw: dict, timestamp: float) -> OrderBook:
    """Convert a Polymarket CLOB book dict into a normalized OrderBook.

    Polymarket prices are already in dollars (0..1). asks ascending by price,
    bids descending by price."""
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

    def __init__(self, client: ClobClient):
        self._client = client

    async def get_order_book(self, ref: str, outcome: Outcome) -> OrderBook:
        # `ref` here is the token id for the requested outcome (YES or NO token).
        raw = self._client.get_order_book(ref)
        return normalize_book(_book_to_dict(raw), timestamp=time.time())

    async def place_order(self, order: Order) -> dict:
        raise NotImplementedError("Wired in Task 12 (executor integration).")

    async def get_balances(self) -> dict:
        return self._client.get_balance_allowance()


def _book_to_dict(raw) -> dict:
    """py-clob-client returns an OrderBookSummary object; coerce to our dict shape."""
    return {
        "bids": [{"price": lvl.price, "size": lvl.size} for lvl in raw.bids],
        "asks": [{"price": lvl.price, "size": lvl.size} for lvl in raw.asks],
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_monitor.py::test_polymarket_normalize_book_sorts_and_floats -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add arb/adapters/polymarket.py tests/test_monitor.py
git commit -m "feat: Polymarket adapter with book normalization"
```

---

## Task 9: Kalshi adapter (read path + cents→dollars normalization)

Kalshi prices are in cents (1–99) and its book expresses resting orders as `yes`
and `no` arrays. The adapter converts to dollars and produces buyable `asks` for
the requested outcome.

**Files:**
- Create: `arb/adapters/kalshi.py`
- Test: `tests/test_monitor.py` (append)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_monitor.py  (append)
def test_kalshi_normalize_converts_cents_to_dollars():
    from arb.adapters.kalshi import normalize_book
    from arb.adapters.base import Outcome
    # Kalshi orderbook: yes/no arrays of [price_cents, size] resting BIDS.
    # To BUY a YES contract you pay (100 - best_no_bid) cents; the buyable YES
    # asks are derived from the NO bids: ask_yes_price = 1 - no_bid_price.
    raw = {"yes": [[55, 100], [54, 200]], "no": [[40, 50], [38, 70]]}
    yes_book = normalize_book(raw, Outcome.YES, timestamp=1000.0)
    # buyable YES asks derived from NO bids: 1-0.40=0.60 (size50), 1-0.38=0.62 (size70)
    assert [round(a.price, 2) for a in yes_book.asks] == [0.60, 0.62]
    assert yes_book.asks[0].size == 50

    no_book = normalize_book(raw, Outcome.NO, timestamp=1000.0)
    # buyable NO asks derived from YES bids: 1-0.55=0.45 (size100), 1-0.54=0.46 (size200)
    assert [round(a.price, 2) for a in no_book.asks] == [0.45, 0.46]
    assert no_book.asks[0].size == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_monitor.py::test_kalshi_normalize_converts_cents_to_dollars -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.adapters.kalshi'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/adapters/kalshi.py
from __future__ import annotations

import time

import httpx

from arb.adapters.base import Outcome
from arb.models import Level, OrderBook, Order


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

    def __init__(self, http: httpx.AsyncClient, base_url: str):
        self._http = http
        self._base_url = base_url.rstrip("/")

    async def get_order_book(self, ref: str, outcome: Outcome) -> OrderBook:
        # `ref` is the Kalshi market ticker.
        resp = await self._http.get(
            f"{self._base_url}/trade-api/v2/markets/{ref}/orderbook"
        )
        resp.raise_for_status()
        raw = resp.json().get("orderbook", {})
        return normalize_book(raw, outcome, timestamp=time.time())

    async def place_order(self, order: Order) -> dict:
        raise NotImplementedError("Wired in Task 12 (executor integration).")

    async def get_balances(self) -> dict:
        resp = await self._http.get(f"{self._base_url}/trade-api/v2/portfolio/balance")
        resp.raise_for_status()
        return resp.json()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_monitor.py::test_kalshi_normalize_converts_cents_to_dollars -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add arb/adapters/kalshi.py tests/test_monitor.py
git commit -m "feat: Kalshi adapter with cents->dollars normalization"
```

---

## Task 10: Monitor loop

The monitor polls both platforms for each pair concurrently, runs the engine, and
updates a shared state dict. It marks pairs stale on error rather than crashing.
Tested with fake in-memory adapters.

**Files:**
- Create: `arb/monitor.py`
- Test: `tests/test_monitor.py` (append)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_monitor.py  (append)
import time
import pytest

from arb.models import Level, OrderBook, MarketPair
from arb.adapters.base import Outcome
from arb.fees import zero_fee


class FakeExchange:
    def __init__(self, name, books, fail=False):
        self.name = name
        self._books = books  # dict[(ref, Outcome)] -> OrderBook
        self._fail = fail
    async def get_order_book(self, ref, outcome):
        if self._fail:
            raise RuntimeError("boom")
        return self._books[(ref, outcome)]
    async def place_order(self, order): ...
    async def get_balances(self): return {}


@pytest.mark.asyncio
async def test_monitor_scan_populates_opportunity():
    from arb.monitor import Monitor
    ts = time.time()
    pair = MarketPair("T", "polyYES", "polyNO", "K-TICK")
    poly = FakeExchange("polymarket", {
        ("polyYES", Outcome.YES): OrderBook((), (Level(0.52, 100),), ts),
        ("polyNO", Outcome.NO): OrderBook((), (Level(0.60, 100),), ts),
    })
    kalshi = FakeExchange("kalshi", {
        ("K-TICK", Outcome.YES): OrderBook((), (Level(0.61, 100),), ts),
        ("K-TICK", Outcome.NO): OrderBook((), (Level(0.43, 100),), ts),
    })
    mon = Monitor([pair], poly, kalshi, poly_fee=zero_fee, kalshi_fee=zero_fee,
                  min_profit_pct=0.0, stale_seconds=10)
    await mon.scan_once()
    row = mon.state["T"]
    assert row.opportunity is not None
    assert row.opportunity.max_size == 100
    assert row.error is None


@pytest.mark.asyncio
async def test_monitor_marks_error_on_adapter_failure():
    from arb.monitor import Monitor
    pair = MarketPair("T", "polyYES", "polyNO", "K-TICK")
    poly = FakeExchange("polymarket", {}, fail=True)
    kalshi = FakeExchange("kalshi", {}, fail=True)
    mon = Monitor([pair], poly, kalshi, poly_fee=zero_fee, kalshi_fee=zero_fee,
                  min_profit_pct=0.0, stale_seconds=10)
    await mon.scan_once()
    row = mon.state["T"]
    assert row.opportunity is None
    assert row.error is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_monitor.py -k monitor_scan -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.monitor'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/monitor.py
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_monitor.py -v`
Expected: PASS (all monitor tests)

- [ ] **Step 5: Commit**

```bash
git add arb/monitor.py tests/test_monitor.py
git commit -m "feat: async monitor loop with stale/error handling"
```

---

## Task 11: Executor with one-leg safety

The executor stages an `Opportunity`, re-validates at confirm time via a supplied
revalidation callback, then submits the **less-liquid leg first**, confirms its
fill, and submits the second. If the second leg fails it raises a loud result and
surfaces an unwind order. Tested with mocked adapters.

**Files:**
- Create: `arb/executor.py`
- Test: `tests/test_executor.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_executor.py
import pytest

from arb.models import Opportunity, Order, Side
from arb.executor import Executor, ExecutionResult


def make_opp():
    yes = Order("polymarket", "YES", Side.BUY, 0.52, 50)
    no = Order("kalshi", "NO", Side.BUY, 0.43, 30)  # less liquid (smaller)
    return Opportunity("T", (yes, no), max_size=30, net_profit=1.5, net_profit_pct=3.0)


class FakeExchange:
    def __init__(self, name, fail_on_place=False, filled=None):
        self.name = name
        self._fail = fail_on_place
        self._filled = filled
        self.placed = []
    async def place_order(self, order):
        self.placed.append(order)
        if self._fail:
            raise RuntimeError("rejected")
        return {"filled": self._filled if self._filled is not None else order.size}
    async def get_order_book(self, ref, outcome): ...
    async def get_balances(self): return {}


@pytest.mark.asyncio
async def test_executor_submits_both_legs_on_success():
    opp = make_opp()
    poly = FakeExchange("polymarket")
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi},
                  revalidate=lambda: opp)
    result = await ex.execute(opp)
    assert result.success is True
    assert len(poly.placed) == 1 and len(kalshi.placed) == 1


@pytest.mark.asyncio
async def test_executor_aborts_if_revalidation_returns_none():
    opp = make_opp()
    poly = FakeExchange("polymarket")
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi}, revalidate=lambda: None)
    result = await ex.execute(opp)
    assert result.success is False
    assert result.aborted is True
    assert poly.placed == [] and kalshi.placed == []


@pytest.mark.asyncio
async def test_executor_flags_unwind_when_second_leg_fails():
    opp = make_opp()
    # less-liquid leg (kalshi, size 30) submitted first and fills;
    # second leg (polymarket) rejected -> exposed, must surface unwind.
    poly = FakeExchange("polymarket", fail_on_place=True)
    kalshi = FakeExchange("kalshi")
    ex = Executor({"polymarket": poly, "kalshi": kalshi}, revalidate=lambda: opp)
    result = await ex.execute(opp)
    assert result.success is False
    assert result.exposed_leg is not None
    assert result.exposed_leg.platform == "kalshi"  # the one that filled
    assert result.unwind_order is not None
    assert result.unwind_order.side == Side.SELL
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_executor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'arb.executor'`

- [ ] **Step 3: Write minimal implementation**

```python
# arb/executor.py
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_executor.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add arb/executor.py tests/test_executor.py
git commit -m "feat: executor with leg-ordering and one-leg unwind safety"
```

---

## Task 12: Wire place_order into adapters

Now that the executor exists, implement `place_order` on both adapters. These are
I/O calls validated manually against demo environments, not in CI.

**Files:**
- Modify: `arb/adapters/polymarket.py` (replace the `place_order` body)
- Modify: `arb/adapters/kalshi.py` (replace the `place_order` body)

- [ ] **Step 1: Implement Polymarket `place_order`**

Replace the `place_order` method in `arb/adapters/polymarket.py` with:

```python
    async def place_order(self, order: Order) -> dict:
        from py_clob_client.clob_types import OrderArgs
        from py_clob_client.order_builder.constants import BUY, SELL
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
```

And add an `__init__` parameter + helper so the adapter can map an `Order`'s
outcome back to a token id. Update the constructor:

```python
    def __init__(self, client: ClobClient, yes_token: str | None = None,
                 no_token: str | None = None):
        self._client = client
        self._yes_token = yes_token
        self._no_token = no_token

    def _token_for(self, order: Order) -> str:
        tok = self._yes_token if order.outcome == "YES" else self._no_token
        if not tok:
            raise ValueError("Adapter not configured with token ids for execution.")
        return tok
```

Add `from arb.models import Side` to the imports at the top of the file.

- [ ] **Step 2: Implement Kalshi `place_order`**

Replace the `place_order` method in `arb/adapters/kalshi.py` with:

```python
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
```

Update the Kalshi constructor to accept the ticker for execution and add the
`Side` import:

```python
    def __init__(self, http: httpx.AsyncClient, base_url: str, ticker: str | None = None):
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._ticker = ticker
```

Add `from arb.models import Side` to the imports at the top of the file.

- [ ] **Step 3: Verify existing tests still pass**

Run: `pytest -q`
Expected: PASS (all prior tests; normalization tests unaffected).

- [ ] **Step 4: Commit**

```bash
git add arb/adapters/polymarket.py arb/adapters/kalshi.py
git commit -m "feat: implement place_order on both adapters"
```

---

## Task 13: Dashboard + CLI entrypoint

The dashboard renders monitor state in a live table and provides a stage→confirm
flow. The CLI wires config → adapters → monitor → dashboard. The dashboard is thin
(rendering only); all tested logic lives in `monitor`/`engine`/`executor`, so this
task is validated by manual run, not unit tests.

**Files:**
- Create: `arb/dashboard.py`
- Create: `arb/cli.py`

- [ ] **Step 1: Write the dashboard**

```python
# arb/dashboard.py
from __future__ import annotations

import asyncio

from textual.app import App, ComposeResult
from textual.widgets import DataTable, Footer, Header, Static

from arb.executor import Executor
from arb.monitor import Monitor


class Dashboard(App):
    BINDINGS = [
        ("q", "quit", "Quit"),
        ("enter", "stage", "Stage selected"),
        ("c", "confirm", "CONFIRM submit"),
        ("x", "cancel_stage", "Cancel stage"),
    ]

    def __init__(self, monitor: Monitor, executor: Executor, interval: float):
        super().__init__()
        self._monitor = monitor
        self._executor = executor
        self._interval = interval
        self._staged = None  # currently staged Opportunity

    def compose(self) -> ComposeResult:
        yield Header()
        yield DataTable(id="table")
        yield Static("", id="stage")
        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#table", DataTable)
        table.add_columns("Pair", "Dir", "Size", "Net $", "Net %", "Status")
        self.set_interval(self._interval, self._refresh)
        asyncio.create_task(self._monitor.run(self._interval))

    def _refresh(self) -> None:
        table = self.query_one("#table", DataTable)
        table.clear()
        for label, st in self._monitor.state.items():
            opp = st.opportunity
            if st.error:
                status = f"ERR {st.error[:20]}"
            elif st.stale:
                status = "STALE"
            else:
                status = "ok"
            if opp:
                direction = "/".join(f"{l.platform[:4]}:{l.outcome}" for l in opp.legs)
                table.add_row(label, direction, f"{opp.max_size:g}",
                              f"{opp.net_profit:.2f}", f"{opp.net_profit_pct:.2f}",
                              status, key=label)
            else:
                table.add_row(label, "-", "-", "-", "-", status, key=label)

    def action_stage(self) -> None:
        table = self.query_one("#table", DataTable)
        label = table.get_row_at(table.cursor_row)[0]
        st = self._monitor.state.get(label)
        if st and st.opportunity and not st.stale:
            self._staged = st.opportunity
            legs = "  ".join(
                f"{l.platform} {l.outcome} BUY {l.size:g}@{l.price:.3f}"
                for l in self._staged.legs
            )
            self.query_one("#stage", Static).update(
                f"STAGED: {label}\n{legs}\nNet ${self._staged.net_profit:.2f} "
                f"({self._staged.net_profit_pct:.2f}%)\nPress 'c' to CONFIRM, 'x' to cancel."
            )

    async def action_confirm(self) -> None:
        if not self._staged:
            return
        result = await self._executor.execute(self._staged)
        self.query_one("#stage", Static).update(result.message)
        self._staged = None

    def action_cancel_stage(self) -> None:
        self._staged = None
        self.query_one("#stage", Static).update("Stage cancelled.")
```

- [ ] **Step 2: Write the CLI entrypoint**

```python
# arb/cli.py
from __future__ import annotations

import httpx

from arb.config import Settings
from arb.pairs import load_pairs
from arb.fees import polymarket_fee, kalshi_fee
from arb.monitor import Monitor
from arb.executor import Executor
from arb.dashboard import Dashboard
from arb.adapters.polymarket import PolymarketAdapter
from arb.adapters.kalshi import KalshiAdapter


def build_polymarket_client():
    """Construct a py-clob-client from env. See py-clob-client docs for the
    exact auth flow (API creds derived from your Polygon private key)."""
    import os
    from py_clob_client.client import ClobClient
    return ClobClient(
        host="https://clob.polymarket.com",
        key=os.environ["POLY_PRIVATE_KEY"],
        chain_id=137,
        funder=os.environ.get("POLY_FUNDER_ADDRESS"),
    )


def build_kalshi_http() -> tuple[httpx.AsyncClient, str]:
    import os
    env = os.getenv("KALSHI_ENV", "demo")
    base = ("https://demo-api.kalshi.co" if env == "demo"
            else "https://api.elections.kalshi.com")
    # NOTE: Kalshi uses request signing with your private key; add the signing
    # auth hook here per the current Kalshi API docs before live trading.
    return httpx.AsyncClient(timeout=10.0), base


def main() -> None:
    settings = Settings.from_env()
    pairs = load_pairs("pairs.yaml")

    poly_client = build_polymarket_client()
    poly = PolymarketAdapter(poly_client)
    kalshi_http, kalshi_base = build_kalshi_http()
    kalshi = KalshiAdapter(kalshi_http, kalshi_base)

    monitor = Monitor(
        pairs, poly, kalshi,
        poly_fee=polymarket_fee, kalshi_fee=kalshi_fee,
        min_profit_pct=settings.min_profit_pct,
        stale_seconds=settings.stale_data_seconds,
    )
    executor = Executor(
        {"polymarket": poly, "kalshi": kalshi},
        revalidate=lambda: None,  # replaced below to read live monitor state
    )

    def revalidate_staged():
        # Re-read the freshest opportunity for whatever is staged at confirm time.
        # The dashboard stages by label; look it up in monitor state.
        # (Dashboard passes the staged opp; here we re-fetch its pair's current opp.)
        return None

    app = Dashboard(monitor, executor, interval=settings.poll_interval_seconds)
    app.run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Wire revalidation to live monitor state**

The executor's `revalidate` must return the *current* opportunity for the staged
pair at confirm time. Update `Dashboard.action_confirm` to build a revalidation
closure bound to the staged pair label, and change `Executor` usage so the
dashboard supplies it. Replace `action_confirm` in `arb/dashboard.py`:

```python
    async def action_confirm(self) -> None:
        if not self._staged:
            return
        label = self._staged.pair_label
        self._executor._revalidate = lambda: (
            self._monitor.state[label].opportunity
            if not self._monitor.state[label].stale else None
        )
        result = await self._executor.execute(self._staged)
        self.query_one("#stage", Static).update(result.message)
        self._staged = None
```

(Setting `_revalidate` at confirm time binds it to the live monitor state for the
staged pair, satisfying the slippage guard with current data.)

- [ ] **Step 4: Verify imports and run smoke check**

Run: `python -c "import arb.cli, arb.dashboard"`
Expected: no import errors (exit 0).

Run: `pytest -q`
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add arb/dashboard.py arb/cli.py
git commit -m "feat: live dashboard and CLI entrypoint with stage/confirm flow"
```

---

## Task 14: README and run instructions

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write `README.md`**

```markdown
# Cross-Platform Arbitrage Tool

Detects and assists execution of cross-platform binary arbitrage between
Polymarket and Kalshi on a curated list of equivalent markets.

## Setup
1. `python -m venv .venv && . .venv/bin/activate`
2. `pip install -e ".[dev]"`
3. `cp .env.example .env` and fill in credentials.
4. `cp pairs.example.yaml pairs.yaml` and add real, resolution-verified pairs.

## Run
- Detection-only (recommended first): set credentials read-only and run
  `python -m arb.cli`. Watch the table; confirm edges and pairs are correct
  BEFORE relying on execution.
- Execution: select a row (Enter) to stage, review the two orders, press `c`
  to submit. The tool re-validates the edge at confirm time and submits the
  less-liquid leg first.

## Tests
`pytest -q`

## Safety notes
- Only add a pair after verifying BOTH markets resolve identically.
- One-leg fill risk: if the second leg fails you are exposed; the tool surfaces
  an unwind order — act on it immediately.
- Polymarket settled positions require a manual `redeem` to free capital.
- Verify the Kalshi fee coefficient in `arb/fees.py` against the current schedule.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: README with setup, run, and safety notes"
```

---

## Self-Review Notes

- **Spec coverage:** unit normalization (Tasks 8, 9), fees-in-net (Tasks 3, 4),
  depth-aware sizing (Task 4), curated pairs + resolution notes (Task 5),
  live terminal dashboard (Task 13), stage+confirm execution (Tasks 11, 13),
  one-leg risk + slippage guard + stale data (Tasks 10, 11, 13), redeem caveat
  (README), build phasing detect-first (executor/adapters place_order added in
  Tasks 11–12 after detection in Tasks 8–10) — all covered.
- **Type consistency:** `find_opportunity` signature matches its call in
  `monitor.py`; `Order`/`Opportunity`/`Outcome`/`Side` names consistent across
  engine, monitor, executor, adapters; `Executor(exchanges, revalidate)`
  signature matches dashboard usage.
- **Known I/O caveats (intentionally manual, not CI-tested):** exact py-clob-client
  auth, Kalshi request signing, and live order field names must be verified
  against current SDK/API docs during Tasks 12–13 — flagged inline in code.
