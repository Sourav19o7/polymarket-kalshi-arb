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
