import numpy as np
from backtest.fiber_limits import PositionLimit, RULES, cost
from test_fiber_carry import bars


def size(rule, shares=200, planned=500, cash=2000., above=False, initial=10000.):
    policy = PositionLimit(rule,[above],initial)
    return policy.orders(0,np.array([planned]),np.array([shares]),np.array([cash]),40.)[0]


def test_limits_only_apply_to_new_shares():
    assert size('fixed300')==100
    assert size('fixed400')==200
    for rule in RULES:
        assert size(rule,shares=400,initial=20000.)==0
        assert size(rule,shares=400,planned=-400)==-400
        assert size(rule,shares=0,planned=100)==100


def test_dynamic_switches_do_not_force_sales():
    assert size('trend',above=True)==500
    assert size('trend',shares=300,above=False)==0
    assert size('profit',cash=2000.)==0
    assert size('profit',cash=2000.01)==500
    assert size('profit',shares=100,cash=5999.)==100


def test_real_cash_and_liquidity_still_constrain_orders():
    b = bars()
    policy = PositionLimit('fixed400',[True],10000.)
    for cash,expected in [(10000.,400),(5000.,300),(2000.,200)]:
        result,trades,_ = cost.run(b,cost.PARAMS,cash_start=cash,end=1,trace=True,
                                   strict_volume=True,timing=policy)
        assert result.shares.iat[0]==expected
        assert trades.cash.ge(0).all()
    b['volume'][0,5] = 100
    result = cost.run(b,cost.PARAMS,cash_start=10000.,end=1,trace=True,strict_volume=True,timing=policy)[0]
    assert result.shares.iat[0]==300
