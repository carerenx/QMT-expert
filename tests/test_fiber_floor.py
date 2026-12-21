import numpy as np
from backtest.fiber_floor import CashFloor, RULES, cost
from test_fiber_carry import bars


def order(policy,shares,cash,planned,quote=10.):
    return policy.orders(0,np.array([planned]),np.array([shares]),np.array([cash]),quote)[0]


def test_initial_cash_reserve_does_not_decay_after_partial_fill():
    p = CashFloor('cash20',6100.,4100.)
    assert order(p,200,4100.,400)==300
    assert order(p,300,3095.,300)==200
    assert p.reserve==820.
    assert order(p,500,1085.,100)==0
    assert p.reductions==3


def test_gain_is_based_on_cash_after_complete_sale_only():
    p = CashFloor('gain50',6000.,4000.)
    assert order(p,200,4000.,-200)==-200
    assert order(p,100,8000.,-100)==-100
    assert p.reserve==0
    assert order(p,0,10000.,900)==700
    assert p.reserve==2000.
    assert order(p,700,2995.,-700)==-700
    assert order(p,0,8000.,700)==500
    assert p.reserve==2000.


def test_combined_uses_larger_floor_without_double_counting():
    p = CashFloor('combined',6000.,4000.)
    order(p,0,8000.,700)
    assert p.reserve==1600.
    order(p,600,1990.,-600)
    order(p,0,12000.,1100)
    assert p.reserve==3000.


def test_minute_replay_respects_cash_after_costs():
    b = bars()
    for rule in RULES:
        p = CashFloor(rule,16500.,8500.)
        result,trades,_ = cost.run(b,cost.PARAMS,end=1,trace=True,strict_volume=True,
                                   timing=p,cash_start=8500.)
        assert result.shares.iat[0]==(400 if rule=='gain50' else 300)
        assert trades.cash.iat[0]>=p.reserve
