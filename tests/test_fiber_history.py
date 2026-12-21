import numpy as np
from Stragety.MiniQMT_Stragety.DayT.DayT_v0658_Intraday import session


def bars():
    price = np.full((1,240),10.)
    return dict(mark=price, open=price.copy(), volume=price*100, previous=[10.])


def test_reverse_next_minute():
    b = bars()
    b['mark'][0,8:10] = [10.5,10.3]
    b['open'][0,10] = 10.3
    orders = session(b,0,2000.,0)
    assert [x[:2] for x in orders] == [(10,-100),(11,100)]


def test_forward_cash_and_blocked_exit():
    b = bars()
    b['mark'][0,8:10] = [9.5,9.7]
    b['open'][0,10] = 9.7
    assert not session(b,0,900.,0)
    assert session(b,0,1000.,0)[1][:2] == (11,-100)
    b['volume'][0,11:] = 0
    assert len(session(b,0,1000.,0)) == 1


def test_timeout():
    b = bars()
    b['mark'][0,8] = 10.5
    assert session(b,0,1000.,0)[1][0] == 230
