import numpy as np
import pandas as pd
from backtest.fiber_peak import RULES, features, targets, cost


def path(prices):
    return np.array([[p,50.,50.,95.,80.,.22] for p in prices])


def test_peak_width_is_fixed_until_higher_close():
    values = path([100.,81.,79.,77.])
    values[1:,5] = .12
    assert targets(values,0,4,'vol').tolist()==[2,2,2,0]
    assert targets(values,0,4,'base').tolist()==[2,0,0,0]
    assert targets(values,0,4,'strong').tolist()==[2,2,2,2]
    values = path([100.,101.,85.])
    values[1,5] = .12
    assert targets(values,0,3,'vol').tolist()==[2,2,0]


def test_trim_persists_to_breakout_or_full_exit():
    values = path([100.,89.,98.,101.,88.,81.])
    assert targets(values,0,6,'trim').tolist()==[2,-1,-1,2,-1,0]


def test_bounce_waits_for_both_low_and_rebound():
    values = path([100.,80.,55.,51.,50.,52.,54.])
    assert targets(values,0,7,'bounce').tolist()==[2,0,0,0,0,0,2]
    assert targets(values,0,7,'base')[3]==2
    assert targets(path([100.,80.,101.]),0,3,'bounce').tolist()==[2,0,2]


def test_split_distinguishes_late_entry_from_rebound_filter():
    values = path([100.,80.,51.,53.,54.])
    values[2,2] = 55.
    assert targets(values,0,5,'strict').tolist()==[2,0,0,0,0]
    assert targets(values,0,5,'latch').tolist()==[2,0,0,2,2]
    assert targets(values,0,5,'bounce').tolist()==[2,0,0,0,2]
    assert targets(path([100.,80.,45.,51.]),0,4,'strict')[-1]==2


def test_feature_alignment_and_prefix_invariance():
    history = pd.Series(np.linspace(10.,30.,160))
    original = features(history)
    assert original[20,0]==history.iloc[79]
    history.iloc[120:] = 1.
    revised = features(history)
    for rule in RULES:
        assert np.array_equal(targets(original,20,100,rule)[:61],targets(revised,20,100,rule)[:61])


def test_base_matches_core_from_nonzero_start():
    prices = pd.Series(np.random.default_rng(672).uniform(20.,90.,400))
    values = features(prices)
    invested = np.bool_(True)
    peak = 0.
    states = targets(values,20,len(values),'base')
    for i in range(20,len(values)):
        p = values[i]
        result = cost.strategy.transition(invested,peak,p[0],p[1],p[2],.8,.175,.475)
        invested = result[0]
        peak = result[1]
        assert states[i]==(2 if invested else 0)
