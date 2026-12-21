import numpy as np
from test_fiber_carry import bars
from backtest.fiber_secondary import Secondary, cost


def bank():
    b = bars()
    b['eligible'] = np.ones(3,dtype=bool)
    return b


def test_no_bank_when_primary_held_or_requested():
    policy = Secondary(bank(),1.)
    policy.session(0,10000.,100,False,0)
    policy.session(1,10000.,0,True,0)
    assert not policy.orders


def test_volume_limited_sale_and_dividend():
    b = bank()
    policy = Secondary(b,1.)
    cash,marks,fee = policy.session(0,10000.,0,False,0)
    assert policy.shares==200 and np.isclose(cash+marks[0],10000.)
    assert np.isclose(cash+marks[1],10000.-fee)
    b['volume'][1,1] = 100
    b['div'][1] = .25
    before = cash
    cash,marks,fee = policy.session(1,cash,0,True,0)
    assert policy.shares==100 and policy.blocked==1
    assert np.isclose(cash,before+50+4000-fee)
    assert np.isclose(cash+marks[0],before+8050)


def test_failed_sale_produces_no_cash_and_retries():
    b = bank()
    policy = Secondary(b,.5)
    cash = policy.session(0,10000.,0,False,0)[0]
    assert policy.shares==100
    b['volume'][1,1] = 0
    assert policy.session(1,cash,0,True,0)[0]==cash
    assert policy.shares==100
    assert policy.session(2,cash,0,True,0)[0]>cash
    assert policy.shares==0


def test_portfolio_marks_and_main_buy_after_sale():
    b = bars()
    policy = Secondary(bank(),1.)
    result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,
                                   instructions=np.array([0,0,2]),secondary=policy)
    assert trades.quantity.tolist()==[-200,200]
    assert [o['qty'] for o in policy.orders]==[200,-200]
    assert np.isclose(curve[241],trades.cash.iat[0])
    assert np.isclose(curve[242],curve[241]-policy.orders[0]['fee'])
    assert np.isclose(curve[-1],result.end.iat[0])
