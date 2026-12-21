import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT import DayT_v0660_Buyback as model


def sample():
    price = np.full((1,240),41.5)
    bars = dict(mark=price,open=price.copy(),volume=price*100,previous=[40.],
                history=pd.Series([40.]*60))
    bars['open'][0,0] = 40.
    price[0,8] = 42.
    return bars


def run(b,rule):
    return model.session(b,0,1200,0,200,*model.RULES[rule])


def test_stop_retries_after_blocked_minute():
    b = sample()
    b['mark'][0,11] = 42.1
    b['volume'][0,12] = 0
    assert run(b,'stop')[1][0]==14
    assert run(b,'timed')[1][0]==220


def test_time_threshold_and_no_lookahead():
    b = sample()
    b['mark'][0,40:] = 41.2
    b['open'][0,41:] = 41.2
    assert run(b,'timed')[1][0]==180
    assert run(b,'stop')[1][0]==230


def test_trend_uses_yesterday():
    b = sample()
    b['history'].loc[60] = 90.
    assert len(run(b,'trend'))==2
    b['history'].loc[59] = 48.
    assert not run(b,'all')
    assert len(run(b,'stop'))==2
