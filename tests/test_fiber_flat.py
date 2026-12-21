import numpy as np
import pandas as pd
from backtest.fiber_flat import KEEP, cost, gaps, indicators, targets
from test_fiber_carry import bars


def test_only_full_sale_starts_gap_and_reentry_dividend_is_lost():
    b = bars()
    b['div'] = np.array([1.,2.,.5])
    trades = pd.DataFrame([
        [b['days'][0],-100,42.,100],
        [b['days'][1],-100,41.,0],
        [b['days'][2],100,39.,100],
    ],columns=['day','quantity','price','shares'])
    leg = list(gaps(b,trades,3))[0]
    assert leg['benefit']==150. and leg['closed'] and leg['days']==1
    mark = list(gaps(b,trades.iloc[:2],3))[0]
    assert mark['benefit']==50. and not mark['closed']


def test_keep_one_lot_when_exit_repeated_then_reinvest():
    b = bars()
    plan = np.array([0,0,2])
    trades = cost.run(b,KEEP,trace=True,strict_volume=True,instructions=plan)[1]
    assert trades.quantity.tolist()==[-100,100]
    assert trades.shares.tolist()==[100,200]


def test_breakout_only_after_exit_and_original_signals_preserved():
    values = np.array([[100.,50.,80.,1.],[80.,50.,80.,1.],[85.,50.,80.,1.],[102.,50.,80.,0.]])
    assert targets(values,0,4,False).tolist()==[2,0,0,2]
    assert targets(values,0,4,True).tolist()==[2,0,2,2]
    values[2] = [50.,40.,49.,0.]
    assert targets(values,0,4,True)[2]==2


def test_breakout_uses_previous_twenty_sessions_and_rising_ma():
    history = pd.Series([10.]*80+[11.,11.,12.])
    result = indicators(history)
    assert result[-3:,3].tolist()==[1.,0.,1.]
    history.iloc[-1] = 1.
    np.testing.assert_array_equal(result[:-1],indicators(history)[:-1])
