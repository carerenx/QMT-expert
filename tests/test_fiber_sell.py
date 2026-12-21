import numpy as np

from Stragety.MiniQMT_Stragety.DayT import DayT_v0661_SellFilter as model


def bars():
    mark = np.full((1,240),40.)
    mark[0,8:10] = [42.,41.5]
    opening = np.full_like(mark,40.)
    opening[0,10] = 41.5
    return dict(mark=mark,open=opening,volume=np.full_like(mark,500.),market=np.zeros_like(mark),previous=[40.])


def test_no_future_leak():
    b = bars()
    result = model.flags(b,0,9)
    assert result['mean'] and result['relative'] and result['vote']
    for key in ['mark','volume','market']:
        b[key][0,10:] = 99.
    assert model.flags(b,0,9)==result


def test_missing_index():
    b = bars()
    b['market'][0] = np.nan
    result = model.flags(b,0,9)
    assert result['mean'] and not result['relative'] and not result['vote']


def test_filter_first_signal_only():
    b = bars()
    assert len(model.session(b,0,2000,0,200,'mean')) == 2
    b['volume'][0,8] = 50000.
    assert model.session(b,0,2000,0,200,'mean') == []


def test_declining_volume_and_second_peak():
    b = bars()
    b['mark'][0,3] = 41.9
    b['volume'][0,3] = 1000.
    b['mark'][0,12] = 41.9
    result = model.flags(b,0,13)
    assert result['volume'] and result['second']
