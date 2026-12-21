import numpy as np

from Stragety.MiniQMT_Stragety.DayT.DayT_v0684_GapFade import session


def bars():
    prices = np.full((1,240),41.)
    prices[0,0] = 42.
    return dict(open=prices.copy(),mark=prices,volume=np.full((1,240),500),previous=[40.])


def test_sell_next_open_and_keep_floor():
    b = bars()
    b['mark'][0,30] = 40.
    b['open'][0,31] = 40.
    assert not session(b,0,2000,1,200,200)
    assert not session(b,0,10,1,300,200)
    orders = session(b,0,2000,1,300,200)
    assert [o[:3] for o in orders]==[(30,-100,40.99),(31,100,40.01)]
    assert all(o[3]>5 for o in orders)


def test_skip_weak_gap_or_insufficient_volume():
    for field,index,value in [('open',0,41.1),('mark',29,42.),('mark',29,40.3),
                              ('volume',25,99),('volume',30,99),('open',30,40.)]:
        b = bars()
        b[field][0,index] = value
        assert not session(b,0,2000,0,200,100)


def test_stop_is_retained_across_failed_buy_and_late_exit_is_not_assumed():
    b = bars()
    b['mark'][0,30] = 42.
    b['volume'][0,31] = 0
    orders = session(b,0,2000,0,200,100)
    assert orders[1][0]==33
    b = bars()
    assert session(b,0,2000,0,200,100)[1][0]==230
    b['volume'][0,230:] = 0
    assert len(session(b,0,2000,0,200,100))==1
