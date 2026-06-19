# Cross-Platform Arbitrage Tool (Polymarket ↔ Kalshi)

Detects and assists execution of cross-platform binary arbitrage between
Polymarket and Kalshi on a curated list of equivalent markets. It is a
**detect + stage/confirm** tool, not an autonomous bot: real money moves only
after an explicit confirm keystroke.

## How the arbitrage works

For one binary event, exactly one of {YES, NO} pays $1.00 at resolution. Holding
**YES on platform A** and **NO on platform B** for the *same* event guarantees a
$1.00 payout:

```
cost = price_YES_A + price_NO_B      net = 1.00 − cost − fees_A − fees_B
```

The engine evaluates both directions, walks both order books to find the max
size where the marginal matched pair is still profitable after fees, and reports
the net edge.

## Workflow at a glance

**1. Verify the live read paths** (Polymarket needs no credentials):

![verify read path](docs/screenshots/01_verify_polymarket.svg)

**2. Find candidate pairs** across both platforms:

![discovery](docs/screenshots/02_discovery.svg)

**3. Run the headless detector** over your curated `pairs.yaml`:

![live scan](docs/screenshots/03_live_scan.svg)

**4. Watch + act in the live dashboard** — `Enter` stages a row, `c` confirms
submission, `x` cancels. The staged panel shows the exact two orders before any
money moves:

![dashboard](docs/screenshots/dashboard.svg)

**Tests** (35, fully covering the pure core):

![tests](docs/screenshots/04_tests.svg)

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"     # or: pip install -e ".[dev]" inside the venv
cp .env.example .env                  # fill in credentials
```

`.env` keys:
- **Kalshi:** `KALSHI_API_KEY_ID`, `KALSHI_PRIVATE_KEY_PATH` (path to your RSA
  PEM), `KALSHI_ENV` (`demo` or `prod`). Kalshi demo has ~no liquidity — use
  `prod` for real data. Kalshi is US-only and geofences by IP; you must reach it
  from an allowed location.
- **Polymarket (execution only):** `POLY_PRIVATE_KEY`, `POLY_FUNDER_ADDRESS`.
  Reading order books needs **no** wallet/keys.

## Verify the live read paths

```bash
# Kalshi (needs .env): prints normalized top-of-book for a ticker
KALSHI_ENV=prod .venv/bin/python verify_kalshi.py <KALSHI_TICKER>

# Polymarket (no creds): prints normalized book for a token id (or YES+NO)
.venv/bin/python verify_polymarket.py <YES_TOKEN_ID> [NO_TOKEN_ID]
```

## Build your pairs

`pairs.yaml` is the curated list of equivalent markets. **Only add a pair after
confirming both markets resolve identically** (same event, same source, same
date) — a mismatch can lose real money on execution.

Find candidates:
```bash
KALSHI_ENV=prod .venv/bin/python -m arb.discovery "<query>"
```
This prints matching Polymarket markets (with `clobTokenIds`) and Kalshi markets
(with tickers). It is a *helper*, not an automatic matcher — you make the final
equivalence judgment. Then edit `pairs.yaml` (see `pairs.example.yaml`).

## Run the detector

```bash
# Headless one-shot scan over pairs.yaml (good first check)
KALSHI_ENV=prod .venv/bin/python live_scan.py
KALSHI_ENV=prod .venv/bin/python live_scan.py --watch   # loop

# Live terminal dashboard (Enter = stage a row, c = CONFIRM submit, x = cancel)
KALSHI_ENV=prod .venv/bin/python -m arb.cli
```

Recommended: run detection read-only first, confirm the edges and your pairs are
real, **then** wire execution (set the Polymarket key) and use the dashboard's
stage/confirm flow.

## Tests

```bash
.venv/bin/python -m pytest -q
```

## Safety notes

- **Only add resolution-verified pairs.** The pair's `resolution_notes` field is
  where you record how you confirmed equivalence.
- **One-leg fill risk.** If the second leg fails after the first fills, you are
  exposed. The executor re-validates the edge at confirm time, submits the
  less-liquid leg first, and surfaces an unwind order if the second fails — act
  on it immediately.
- **Polymarket redeem.** Settled Polymarket positions require a manual `redeem`
  to free capital (not automated in v1).
- **Verify fees.** The Kalshi fee coefficient (`0.07`) in `arb/fees.py` should be
  checked against the current Kalshi schedule.
- **Geo/compliance.** Confirm your access to Kalshi complies with its terms.

## Layout

```
arb/
  models.py        engine.py       fees.py        config.py
  pairs.py         discovery.py    monitor.py     dashboard.py
  executor.py      clients.py      cli.py
  adapters/        base.py  polymarket.py  kalshi.py  kalshi_auth.py
verify_kalshi.py   verify_polymarket.py   live_scan.py   demo_detect.py
pairs.yaml         pairs.example.yaml
```
