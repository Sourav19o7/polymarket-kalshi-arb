# Cross-Platform Prediction-Market Arbitrage Tool — Design

**Date:** 2026-06-17
**Status:** Approved (design); pending implementation plan

## 1. Summary

A Python terminal application that watches a curated list of
Polymarket↔Kalshi market pairs, continuously computes the real
(post-fee, post-slippage) cross-platform arbitrage on each, displays it in
a live-updating table, and lets the user stage two orders and submit them
with a single confirmation keystroke.

The tool is a **detect + assist-execution** system, not a fully autonomous
bot: real money moves only after an explicit human confirm.

## 2. Scope and key decisions

| Decision | Choice |
|---|---|
| Goal of v1 | Detect opportunities + assist execution (human pulls the trigger) |
| Arbitrage model | Cross-platform binary: Polymarket vs Kalshi, same real-world event |
| Platform access | Both ready: Kalshi (KYC + API key), Polymarket (funded USDC/Polygon wallet + API) |
| Language/stack | Python |
| Market matching | Curated manual pairs (Polymarket token IDs ↔ Kalshi ticker), expandable over time |
| Interface | Live terminal dashboard |
| Execution mode | Stage + confirm-to-submit (compute size, show both orders, submit via API only on confirm keystroke) |

**Explicitly out of scope for v1:** internal binary-complement arbitrage,
multi-outcome/subset arbitrage, automated market matching (fuzzy/LLM),
web dashboard, automated redeem of settled positions, fully autonomous
trading.

## 3. The arbitrage math

For a single binary event, exactly one of {YES, NO} pays $1.00 at
resolution. Holding **YES on platform A** and **NO on platform B** for the
same event guarantees a $1.00 payout regardless of outcome:

```
cost   = price_YES_A + price_NO_B      (per matched 1-contract pair)
payout = $1.00                          (guaranteed)
net    = 1.00 − cost − fees_A − fees_B
```

The engine evaluates **both directions**
(YES-Polymarket / NO-Kalshi *and* YES-Kalshi / NO-Polymarket) and selects
the cheaper. Correctness requirements:

- **Unit normalization.** Polymarket prices in USDC dollars (0.00–1.00),
  Kalshi in cents (1–99). Both contracts settle to $1.00. All internal math
  is in dollars; adapters normalize at the boundary.
- **Fees included in net, not estimated after.** Kalshi trading fee
  ≈ `0.07 × contracts × P × (1 − P)` (configurable; verify against current
  Kalshi schedule). Polymarket trading fee currently ~0 but incurs Polygon
  gas. Net profit is computed after both legs' fees.
- **Depth-aware sizing.** A price gap typically exists only for limited
  size. The engine walks both order books in tandem and finds the maximum
  size at which the *marginal* matched pair is still profitable after fees —
  not merely the top-of-book spread.

## 4. Architecture

### Components (isolated, independently testable)

| Module | Responsibility | Depends on |
|---|---|---|
| `adapters/polymarket.py` | Wrap Polymarket API behind common interface: `get_order_book()`, `place_order()`, `get_balances()`. Normalize prices to dollars. | py-clob-client |
| `adapters/kalshi.py` | Same common interface for Kalshi REST API + auth. Normalize cents→dollars. | Kalshi REST |
| `models.py` | Normalized domain types: `OrderBook` (bids/asks as (price_dollars, size)), `MarketPair`, `Opportunity`. | — |
| `pairs.yaml` + `pairs.py` | Load curated pairs: human label, Polymarket YES/NO token IDs, Kalshi ticker, notes confirming identical resolution rules. | models |
| `fees.py` | Pure per-platform fee functions. | — |
| `engine.py` | **Core.** Pure function: two `OrderBook`s + fee functions → best `Opportunity` (direction, max size, net $ and %). | models, fees |
| `monitor.py` | Async orchestration loop: fetch both books concurrently per pair, run engine, update shared state. Rate-limit and backoff aware. | adapters, engine |
| `dashboard.py` | Live Textual table; highlight rows over profit threshold; row-select → stage panel. | monitor state |
| `executor.py` | Submit both legs on confirm; handle partial-fill / one-leg-failure safety policy. | adapters |
| `config.py` + `.env` | API keys, poll interval, profit threshold, max capital per trade. | — |

### Data flow

```
pairs.yaml → pairs registry → monitor loop
   → adapters fetch both order books concurrently
   → engine computes best Opportunity (depth-walked, post-fee)
   → shared state → dashboard renders live table
   → user selects row → executor stages two orders
   → confirm keystroke → executor submits leg-by-leg → fills reported back
```

## 5. Risk handling

- **One-leg fill risk (highest-severity).** If leg A fills and leg B does
  not, the position is unhedged and exposed. v1 policy:
  1. Re-fetch both order books at confirm time; abort if the edge has
     vanished (slippage guard).
  2. Submit the **less-liquid leg first**; confirm its fill.
  3. Submit the second leg; if it fails, raise a loud alert and offer a
     one-click unwind of the first leg.
- **Stale data.** Every order book is timestamped; execution is blocked if
  data is older than a configurable threshold (N seconds).
- **API errors / rate limits.** Per-adapter retry with backoff; on
  persistent failure mark the pair "stale" in the dashboard rather than
  crashing the loop.
- **Capital / redeem lock.** Polymarket requires a manual `redeem` call at
  settlement to free capital. Surfaced in the UI as a caveat in v1; tracked
  but not automated.
- **Resolution-rule mismatch.** Curated pairs must resolve identically. The
  pair config carries a notes field; the user is responsible for verifying
  resolution equivalence before a pair is marked tradeable.

## 6. Testing strategy

- **`engine.py` (priority).** Pure unit tests with synthetic order books:
  direction selection, depth-walking, fee inclusion, and edge cases (empty
  book, crossed book, gap that disappears after one level, sub-threshold
  spreads).
- **`fees.py`.** Unit tests against known fee examples per platform.
- **Adapters.** Integration tests against sandbox/demo environments where
  available (Kalshi demo env; Polymarket testnet); mocked in CI.
- **`executor.py`.** Tests for partial-fill and one-leg-failure handling
  with mocked adapters, including the unwind path.

## 7. Build phasing (single spec, ordered build)

1. **Detection read-only first.** Build everything except `executor.py`
   (models, adapters' read paths, fees, engine, monitor, dashboard). Run it
   live to verify the edges are real and curated pairs resolve identically.
2. **Wire execution last.** Add `executor.py` (stage + confirm-to-submit)
   once the detector is trusted. The architecture supports this as a clean
   bolt-on; no rework of earlier modules.

## 8. Implementation addendum (corrections found during live testing — 2026-06-20)

These supersede earlier statements where they conflict:

- **Kalshi prices are in DOLLARS, not cents.** Section 3's "Kalshi in cents
  (1–99)" reflected older docs. The current Kalshi API returns an `orderbook_fp`
  object with `yes_dollars`/`no_dollars` arrays of `[price_dollars, size]`, and
  market objects use `_dollars`/`_fp` suffixed fields. The adapter parses this
  (legacy cents kept as a fallback). Verified live against prod.
- **Read paths use async `httpx`, not the vendor SDKs.** Both adapters fetch
  order books over `httpx` (Kalshi REST with RSA-PSS signing; Polymarket public
  `/book`). `py-clob-client` is used only for Polymarket order *placement*, since
  its sync client would block the async monitor loop.
- **Auth.** Kalshi signs every request (`timestamp + METHOD + path`, RSA-PSS over
  SHA-256) via an `httpx.Auth` hook in `arb/adapters/kalshi_auth.py`. Polymarket
  reads need no auth.
- **Tooling added beyond the original plan:** `arb/discovery.py` (find candidate
  pairs), `live_scan.py` (headless detector), `verify_kalshi.py` /
  `verify_polymarket.py` (live read-path checks).
- **Access note.** Kalshi prod is US-only/geofenced; it was reachable in testing
  only via VPN. The live tool must run from an allowed connection.
