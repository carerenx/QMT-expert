import numpy as np
from Stragety.MiniQMT_Stragety.DayT.DayT_v0659_CostGate import choose, session


def test_minimum_economic_lot_and_inventory():
    assert choose(20,20,1000,200,-1,0,400)==-200
    assert choose(20,20,1000,100,-1,0,400)==0
    assert choose(40,40,1000,200,-1,0,400)==-100
    assert choose(40,40,1000,200,-1,200,150)==0


def test_buyback_reserve_and_limits():
    assert choose(40,40,100,200,-1,100,500)==0
    assert choose(40,40,2000,200,1,100,500)==0
    assert choose(44,40,5000,200,-1,100,500)==0


def test_trade_after_completed_signal():
    price = np.full((1,240),40.)
    b = dict(mark=price,open=price.copy(),volume=price*100,previous=[40.])
    price[0,8:10] = [42.,41.5]
    b['open'][0,10] = 41.5
    assert [x[:2] for x in session(b,0,1000,0,200,.04,0)]==[(10,-100),(11,100)]
    assert not session(b,0,1000,0,200,.06,0)
