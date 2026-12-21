import numpy as np
from backtest.fiber_restore import Restore, cost
from test_fiber_carry import bars


def order(policy, shares, cash, planned, quote=10., day=0):
    return policy.orders(day,np.array([planned]),np.array([shares]),np.array([cash]),quote)[0]


def test_fiber_case_and_insufficient_cash():
    policy = Restore('restore',6983.58,[False])
    assert order(policy,0,29095.05,200,124.27)==200
    assert policy.restored==1
    assert order(policy,0,15000.,100,124.27)==100
    assert order(policy,100,1000.,0,124.27)==0
    assert order(policy,100,13000.,100,124.27)==100
    assert order(policy,200,1200.,-200)==-200


def test_optional_lots_use_peak_gain_and_completed_trend():
    policy = Restore('trend',4000.,[False,True])
    assert order(policy,0,10000.,900)==600
    assert order(policy,0,10000.,900,day=1)==800
    assert order(policy,0,8000.,700)==400
    assert policy.peak_gain==6000.
    assert policy.reduced==3


def test_no_reserve_before_profitable_exit():
    policy = Restore('restore',10000.,[True])
    assert order(policy,200,4100.,400)==400
    assert order(policy,0,8000.,700)==700
    assert not policy.peak_gain


def test_restore_cannot_bypass_execution_capacity():
    b = bars()
    b['volume'][0,5] = 100
    policy = Restore('restore',5000.,[False])
    policy.peak_gain = 5000.
    result,trades,_ = cost.run(b,cost.PARAMS,end=1,trace=True,strict_volume=True,
                               timing=policy,cash_start=12000.)
    assert trades.quantity.tolist()==[100]
    assert result.shares.iat[0]==300
