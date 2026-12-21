import numpy as np

from backtest.fiber_onemore import confirmed, cost, session
from test_fiber_carry import bars


def test_first_affordable_signal_waits_for_next_open():
    b = bars()
    b['mark'][0,6] = 39.
    b['open'][0,7] = 39.05
    order, = session(b,0,3950.,1,100)
    assert order[:2]==(7,100)
    assert np.isclose(order[2],39.06)
    assert order[2]*100+order[3]<=3950.
    assert not session(b,0,5000.,1,100)
    assert not session(b,0,3900.,1,100)


def test_rebound_waits_for_a_low_and_rechecks_affordability():
    b = bars()
    b['mark'][0,6:10] = [39.,38.,38.1,38.3]
    b['open'][0,10] = 38.3
    order, = session(b,0,3950.,0,100,confirmed)
    assert order[0]==10
    b['mark'][0,9] = 40.
    assert not session(b,0,3950.,0,100,confirmed)
    assert confirmed(np.array([31.,30.,29.]),np.array([0,1,2])) is None


def test_failed_first_attempt_not_retried_and_cutoff_respected():
    b = bars()
    b['mark'][0,6:] = 39.
    b['open'][0,7:] = 39.
    b['volume'][0,7] = 99
    assert not session(b,0,3950.,0,200)
    b['mark'][0,6:230] = 40.
    assert not session(b,0,3950.,0,200)
    b['mark'][0,229] = 39.
    assert session(b,0,3950.,0,200)[0][0]==230


def test_initial_shares_scale_cash_equity_and_dividend_benchmark():
    b = bars()
    b['div'][1] = .1
    for shares in [100,200,400]:
        result,trades,curve = cost.run(b,cost.PARAMS,cash_start=100.,shares_start=shares,
                                       trace=True,strict_volume=True,intraday=session)
        assert trades.empty
        assert curve[0]==100.+40.*shares
        assert np.isclose(result.hold.iat[0],(.1*shares)/curve[0])
        assert np.isclose(curve[-1],curve[0]+.1*shares)


def test_buy_changes_equity_only_from_fill_and_day_exit_has_priority():
    b = bars()
    b['mark'][0,6] = 39.
    b['open'][0,7] = 39.
    _,trades,curve = cost.run(b,cost.PARAMS,cash_start=3950.,shares_start=100,trace=True,
                              strict_volume=True,intraday=session)
    assert trades.quantity.tolist()==[100]
    assert curve[7]==3950.+3900.
    assert np.isclose(curve[8],trades.cash.iat[0]+200*40.)
    _,trades,_ = cost.run(b,cost.PARAMS,cash_start=3950.,shares_start=100,trace=True,
                          strict_volume=True,intraday=session,instructions=np.zeros(3))
    assert trades.quantity.tolist()==[-100]
