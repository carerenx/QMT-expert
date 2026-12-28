import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0709_PeakFilter import PeakFilter, filters


def test_volume_window_and_causality():
    history = pd.Series(np.arange(90., 0., -1))
    volume = np.full((31, 240), 10.)
    masks = filters(history, volume)
    assert not masks['volume'][24]
    assert masks['both'][25]
    volume[25:] = 0.
    history.iloc[85:] = 1000.
    changed = filters(history, volume)
    for name in masks:
        np.testing.assert_array_equal(changed[name][:26], masks[name][:26])
    assert not changed['volume'][26]
    assert not changed['trend'][26]


def test_flat_ma_and_nonoverlapping_volume():
    volume = np.full((26, 240), 100.)
    volume[0] = 200.
    masks = filters(pd.Series(np.ones(85)), volume)
    assert not masks['trend'][25]
    assert not masks['volume'][25]


def test_failed_filter_stays_locked_until_new_high():
    policy = PeakFilter([False, True, True, False])
    for _ in range(10):
        policy.close(87.5, 100, True, True, 100)
    assert policy.orders(0, [0], [500], [0], 87) == [0]
    policy.close(100, 100, True, True, 100)
    for _ in range(10):
        policy.close(87, 100, True, True, 100)
    assert policy.orders(1, [0], [500], [0], 87) == [0]
    policy.close(101, 100, True, True, 101)
    for _ in range(10):
        policy.close(87, 101, True, True, 101)
    assert policy.orders(2, [0], [500], [0], 87) == [-200]
    assert policy.orders(3, [0], [400], [0], 87) == [-100]
    policy.close(80, 101, True, False, 101)
    assert policy.orders(3, [-400], [400], [0], 80) == [-400]
    assert policy.decisions == [0, 2]
