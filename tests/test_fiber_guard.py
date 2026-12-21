import numpy as np
import pandas as pd
import pytest

from backtest.fiber_guard import BreakoutGuard, evaluate


def test_pending_and_peak():
    guard = BreakoutGuard(20,0)
    guard.close(205.,200.,False,True,0.)
    assert guard.close(198.,0.,True,True,0.) == (True,0.)
    assert guard.starts == 0
    guard.buy(198.)
    guard.close(215.,0.,True,True,0.)
    guard.buy(210.)
    assert guard.remaining == 19
    assert guard.close(200.,0.,True,True,0.) == (True,0.)
    assert guard.close(199.,0.,True,True,0.) == (False,215.)
    assert guard.stops == 1


@pytest.mark.parametrize('day,full',[(10,False),(11,True)])
def test_expiry_counts_from_fill(day,full):
    guard = BreakoutGuard(10,5)
    guard.close(221.,200.,False,True,0.)
    guard.buy(220.)
    for _ in range(day-1):
        guard.close(211.,0.,True,True,0.)
    assert guard.close(209.,0.,True,True,0.)[0] == full


def test_deep_recovery_and_normal_exit_cancel_protection():
    guard = BreakoutGuard(20,10)
    guard.close(101.,200.,False,True,0.)
    guard.buy(100.)
    assert guard.starts == 0
    guard.close(210.,200.,False,True,0.)
    guard.buy(210.)
    guard.close(160.,220.,True,False,220.)
    assert guard.remaining == 0
    assert guard.stops == 0


def test_filled_breakout_sells_next_day_and_retries():
    history = pd.Series([100.]*79+[200.,160.,203.,198.,196.,194.])
    days = pd.bdate_range('20250102', periods=len(history)-59).strftime('%Y%m%d').to_numpy()
    prices = np.full((len(days),240), 100.)
    bars = dict(days=days, history=history, mark=prices, close=prices, open=prices,
                previous=prices[:,0], volume=prices*100, div=np.zeros(len(days)))
    bars['volume'][-3,5] = 0
    row, trades = evaluate(bars,'20_0')
    assert trades.day.tolist() == list(days[[-5,-4,-2]])
    assert trades.quantity.tolist() == [-200,200,-200]
    assert row['starts'] == row['stops'] == 1
