import numpy as np
from backtest.fiber_minute import signal, cost
from test_fiber_carry import bars


def test_dip_then_recovery_and_causal_mean():
    b = bars()
    b['mark'][0,5:8] = [39.7,39.6,39.7]
    assert signal(b,0,'dip')==5
    assert signal(b,0,'weighted')==5
    assert signal(b,0,'bounce')==7
    b['volume'][0,6:] = 1000000
    b['mark'][0,6:] = 20.
    assert signal(b,0,'weighted')==5
    b['volume'][0,5] = 0
    assert signal(b,0,'weighted')!=5


def test_timeout_and_lost_affordability():
    b = bars()
    assert signal(b,0,'dip')==29
    result,trades,curve = cost.run(b,cost.PARAMS,cash_start=4100.,end=1,trace=True,
                                   strict_volume=True,add_minute=lambda b,i: signal(b,i,'dip'))
    assert trades.empty
    assert result.shares.iat[0]==200
    assert len(curve)==241


def test_buy_only_after_signal_and_cap_at_original_size():
    b = bars()
    b['mark'][0,6:] = 39.
    b['open'][0,7:] = 39.
    result,trades,curve = cost.run(b,cost.PARAMS,cash_start=7900.,end=1,trace=True,
                                   strict_volume=True,add_minute=lambda b,i: signal(b,i,'dip'))
    assert trades.quantity.tolist()==[100]
    assert trades.price.iat[0]==39.
    assert curve[7]==7900.+200*39.
    assert np.isclose(curve[8],curve[7]-trades.fee.iat[0])
    assert result.end.iat[0]==curve[-1]


def test_next_minute_empty_prevents_fill_without_changing_signal():
    b = bars()
    b['mark'][0,6] = 39.
    b['open'][0,7] = 39.
    b['volume'][0,7] = 0
    assert signal(b,0,'dip')==6
    assert cost.run(b,cost.PARAMS,cash_start=4100.,end=1,trace=True,strict_volume=True,
                    add_minute=lambda b,i: signal(b,i,'dip'))[1].empty


def test_cap_rejects_timeout_above_morning_limit():
    b = bars()
    for cap in [False,True]:
        result,trades,_ = cost.run(b,cost.PARAMS,cash_start=5000.,end=1,trace=True,
                                   strict_volume=True,add_minute=lambda b,i: 29,cap_add=cap)
        assert trades.empty==cap
        assert result.shares.iat[0]==(200 if cap else 300)
