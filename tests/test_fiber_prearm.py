import numpy as np
import pandas as pd
from backtest.fiber_prearm import PreArm, RULES, signals, cost
from test_fiber_carry import bars


def test_weakness_does_not_repeat_sale_and_retries_partial_fill():
    flags = np.array([[False,True,False,False]]*4)
    policy = PreArm('half20',flags,4)
    for i,held in enumerate([500,400,300,300]):
        order = policy.orders(i,np.array([100]),np.array([held]),None,None)
        assert order[0]==min(0,300-held)
    assert policy.entries==1
    for held in [100,200]:
        pause = PreArm('pause',flags,4)
        assert pause.orders(0,np.array([200]),np.array([held]),None,None)[0]==0


def test_recovery_and_permanent_handover():
    flags = np.array([[0,1,0,0],[0,0,1,0],[1,0,1,1],[0,1,0,0]],dtype=bool)
    for rule in RULES:
        policy = PreArm(rule,flags,2)
        planned = np.array([100])
        shares = np.array([200])
        policy.orders(0,planned,shares,None,None)
        held = np.array([200 if rule=='pause' else 100])
        assert policy.orders(1,planned,held,None,None)[0]==(0 if rule=='half60' else 100)
        assert policy.orders(2,planned,held,None,None)[0]==100
        assert policy.orders(3,np.array([-100]),held,None,None)[0]==-100


def test_first_armed_index_and_risk_use_only_prior_closes():
    history = pd.Series([10.]*79+[18.,14.,13.])
    flags = signals(history)
    assert flags[20,0] and not flags[19,0]
    history.iloc[80:] = 1000.
    np.testing.assert_array_equal(flags[:21],signals(history)[:21])
    weak = signals(pd.Series([10.]*80+[8.]))
    assert weak[-1,1]


def test_execution_waits_for_liquidity():
    b = bars()
    b['volume'][0,5] = 0
    policy = PreArm('half60',np.array([[False,True,False,False]]*3),3)
    result,trades,_ = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,timing=policy)
    assert trades.quantity.tolist()==[-100]
    assert trades.day.iat[0]==b['days'][1]
    assert result.shares.iat[0]==100
