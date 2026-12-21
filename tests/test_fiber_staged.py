import numpy as np
import pandas as pd

from backtest.fiber_staged import evaluate
from Stragety.MiniQMT_Stragety.DayT.DayT_v0654_StagedCycle import Rule, targets


def test_trend_and_retained_peak():
    closes = pd.Series([100.]*79 + [200., 164.] + [164.]*16 + [160., 149., 201.])
    rule = Rule(trend=True, trim=True)
    states = list(targets(closes, rule))
    assert states[80] == 2
    assert states[-3:] == [-1, 0, 2]
    assert list(targets(closes[:90], rule)) == states[:90]


def test_deep_gap_skips_trim_and_scale_needs_rebound():
    closes = pd.Series([100.]*79 + [200., 145.] + [110.]*5 + [120., 201.])
    states = list(targets(closes, Rule(trim=True, scale_in=True)))
    assert states[80] == 0
    assert states[-2:] == [1, 2]


def test_half_target_does_not_halve_every_day():
    history = pd.Series([100.]*79 + [200.]*20 + [164., 161., 159., 149., 201.])
    days = pd.bdate_range('20250102', periods=len(history)-59).strftime('%Y%m%d').to_numpy()
    prices = np.full((len(days),240), 100.)
    bars = dict(days=days, history=history, mark=prices, close=prices, open=prices,
                previous=prices[:,0], volume=prices*100, div=np.zeros(len(days)))
    bars['volume'][-5,5] = 0
    row, trades = evaluate(bars, 'trend_trim')
    assert trades.day.tolist() == list(days[[-4,-2,-1]])
    assert trades.quantity.tolist() == [-100,-100,200]
    assert row['shares'] == 200
