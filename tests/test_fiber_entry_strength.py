import numpy as np
import pytest

from backtest.fiber_entry_strength import EntryStrength, LotGap
from Stragety.MiniQMT_Stragety.DayT.DayT_v0704_EntryStrength import strength


def make(mode='either', trend=False, surge=False):
    history = np.full(90, 24.)
    if trend:
        history[:80] = np.arange(80.) + 1
    volume = np.full(30, 100.)
    volume[20] = 150. if surge else 149.
    rule = EntryStrength(LotGap(), history, volume, np.full(30, 23.), mode)
    rule.close(history[79], 50., False, True, 0.)
    return rule


def plan(rule, day=20, held=0, qty=400):
    return rule.orders(day, [qty], [held], [11600], 24.)[0]


@pytest.mark.parametrize('mode,trend,surge,expected', [
    ('either',False,False,200), ('either',False,True,400), ('either',True,False,400),
    ('trend',False,True,200), ('surge',True,False,200), ('both',True,True,400),
    ('both',True,False,200), ('reverse',False,False,400)])
def test_first_order(mode, trend, surge, expected):
    rule = make(mode, trend, surge)
    assert plan(rule) == expected
    rule.buy(24.)
    assert (rule.gap.active is None) == (expected == 400)
    assert len(rule.decisions) == 1


def test_future_data_does_not_change_decision_and_fill_locks_wait():
    rule = make()
    rule.history[80:] = 10000
    rule.volume[21:] = 10000
    assert plan(rule) == 200
    rule.buy(24.)
    rule.close(10000., 0., True, True, 0.)
    assert plan(rule, 21, 200, 200) == 0
    assert plan(rule, 22, 200, 300) == 300
    rule.buy(20.)
    assert len(rule.decisions) == 1


def test_recheck_after_no_fill_and_ignore_weak_price():
    rule = make(surge=True)
    rule.previous[20] = 24.
    assert plan(rule) == 200
    assert not rule.decisions
    rule.volume[21] = 160
    rule.close(24., 0., True, True, 0.)
    assert plan(rule, 21) == 400
    rule.buy(24.)
    assert rule.decisions[0]['day'] == 21
    assert rule.gap.active is None


def test_zero_volume_median_and_flat_average():
    assert strength([24.] * 25, [0.] * 20 + [100.], 23., 24.) == (False, 0., True)


def test_equal_count_random_allocation():
    import pandas as pd
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from unittest.mock import patch
    from backtest import fiber_entry_strength as study

    key = dict(group='recent', start='20250102', slip=0, pct=100)
    data = pd.DataFrame([dict(key, code='A', base=.20, main=.10, either=.20),
                         dict(key, code='B', base=.10, main=.30, either=.30)])
    prior = data[study.KEY].assign(mode='main', day='20260105', extra=100, reached=True)
    chosen = data[study.KEY].assign(mode='either', day='20260105', trend=False,
                                    ratio=[2.,1.], up=True, direct=[True,False])
    with TemporaryDirectory() as folder, patch.object(study, 'OUT', Path(folder)):
        study.audit(data, chosen, prior)
        stats = pd.read_csv(Path(folder)/'first.csv')
        assert stats.random_gain.mean() == pytest.approx(-.025)
        assert stats.selection_gain.mean() == pytest.approx(.075)
