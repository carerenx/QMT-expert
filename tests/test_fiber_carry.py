import numpy as np
import pandas as pd
from backtest.fiber_carry import Carry, cost


def bars():
    prices = np.full((3,240),40.)
    b = dict(mark=prices,close=prices,open=prices.copy(),volume=prices*100,
             days=np.array(['20250102','20250103','20250106']),div=np.zeros(3),
             previous=np.full(3,40.),history=pd.Series([40.]*62))
    prices[0,8] = 42.
    prices[0,9:] = 41.5
    b['open'][0,10:] = 41.5
    return b


def test_cycle_cash_reserved_and_reentry_after_overnight():
    b = bars()
    state = Carry(b,1)
    result,trades,_ = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,carry=state)
    assert trades.quantity.tolist()==[-100,100]
    assert state.rounds[0]['end_minute']==10
    assert state.rounds[0]['days']==1
    assert result.shares.iat[0]==200


def test_minimum_inventory_and_liquidity_retry():
    b = bars()
    state = Carry(b,0)
    assert state.session(b,0,1000,0,100)==[]
    b['volume'][0,229:] = 0
    assert len(state.session(b,0,1000,0,200))==1
    assert state.pending
    state.morning(b,1,True)
    assert state.session(b,1,5000,0,100)[0][1]==100
    assert state.rounds[0]['reason']=='expiry'


def test_cycle_exit_cancels_buy_and_accounts_for_dividend():
    b = bars()
    state = Carry(b,3)
    state.session(b,0,1000,0,200)
    b['div'][1] = .3
    state.morning(b,1,False)
    assert not state.pending
    assert state.rounds[0]['reason']=='cycle_mark'
    assert state.rounds[0]['lost_div']==30


def test_stop_trigger_persists():
    b = bars()
    b['mark'][0,20] = 43.
    b['volume'][0,21] = 0
    state = Carry(b,5)
    assert state.session(b,0,1000,0,200)[1][0]==23
    assert state.rounds[0]['reason']=='stop'
