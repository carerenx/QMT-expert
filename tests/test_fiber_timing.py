import numpy as np
import pandas as pd
from backtest.fiber_timing import Timing, cost
from test_fiber_carry import bars


def order(state, i, planned=100, shares=200, cash=4100.):
    return state.orders(i,np.array([planned]),np.array([shares]),np.array([cash]),40.)[0]


def test_wait_expires_even_if_cash_was_insufficient_in_between():
    state = Timing(pd.Series([40.]*65),['wait'])
    assert order(state,0)==0
    assert order(state,1,0,cash=3990)==0
    assert order(state,2)==0
    assert order(state,3)==100
    assert order(state,4,shares=300)==0


def test_never_delay_exit_or_first_entry():
    for rule in ['wait','trend','pause']:
        state = Timing(pd.Series(np.arange(100.,30.,-1)),[rule])
        assert order(state,0)==0
        assert order(state,1,-200)==-200
        assert order(state,2,shares=0)==100
        assert order(state,3,shares=100)==0


def test_previous_close_and_five_day_change_are_separate():
    history = pd.Series([50.]*54+[39.]*5+[40.,100.])
    assert order(Timing(history,['trend']),0)==0
    assert order(Timing(history,['pause']),0)==100
    assert order(Timing(history,['trend']),1)==100


def test_buffer_only_reduces_lots_and_does_not_deduct_cash():
    state = Timing(pd.Series([40.]*65),['wait'])
    assert order(state,0,200,cash=8100.)==100
    b = bars()
    result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,end=1,
                                   cash_start=4100.,timing=Timing(b['history'],['wait']))
    assert trades.empty
    assert result.end.iat[0]==curve[-1]==4100.+200*b['close'][0,-1]
