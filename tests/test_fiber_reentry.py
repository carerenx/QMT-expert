import pandas as pd
import pytest

from backtest.fiber_reentry import model, orders_stats


def signals(rule, tail, last_volume=100):
    series = pd.Series([100.]*79 + [200.,160.] + tail)
    volume = pd.Series(100., index=series.index)
    volume.iloc[-1] = last_volume
    return list(model.targets(series, volume, rule))[80:]


def test_breakout_and_confirmation():
    prices = [201.,202.,199.,201.,202.,203.]
    assert signals('original',prices)[1] == 2
    assert signals('three',prices) == [0,0,0,0,0,0,2]
    assert signals('retest',prices)[:4] == [0,0,0,2]
    assert signals('early',[181.]) == [0,2]
    assert signals('deep',prices) == [0]*7


@pytest.mark.parametrize('rule', model.RULES)
def test_deep_reentry_unchanged(rule):
    assert signals(rule,[95.,94.,93.,92.,91.,105.]) == [0]*6+[2]


def test_volume_uses_previous_twenty_sessions():
    assert signals('volume',[201.],149)[-1] == 0
    assert signals('volume',[201.],150)[-1] == 2


def test_partial_sales_and_extra_buys():
    fills = pd.DataFrame(dict(quantity=[100,-100,-200,100,100,-100], price=[5,8,5,6.1,7,8]))
    assert orders_stats(fills) == dict(entries=1,higher=1)
