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
