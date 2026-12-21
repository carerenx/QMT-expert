from functools import partial
from backtest.fiber_reserve import admits, Carry
from test_fiber_carry import bars


def test_603823_cash_gap():
    assert admits(34.03,32.58,261.58262,steps=1)
    assert not admits(34.03,32.58,261.58262,steps=2)
    assert not admits(34.03,32.58,261.58262,steps=3)


def test_reserve_includes_costs_and_worst_sale_price():
    # 40 * .997 = 39.88, 40 * 1.21 = 48.40
    assert not admits(40.,40.,862.,steps=2)
    assert admits(40.,40.,865.,steps=2)
    assert not admits(40.,40.,865.,steps=3)


def test_rejected_sale_leaves_no_pending_order():
    b = bars()
    state = Carry(b,1,partial(admits,steps=3))
    assert state.session(b,0,1000,0,200)==[]
    assert state.blocked==1 and not state.pending
    assert state.session(b,0,2200,0,200)[0][1]==-100


def test_cash_failure_counted_once_per_sale():
    b = bars()
    state = Carry(b,1)
    state.session(b,0,1000,0,200)
    assert state.session(b,1,3900,0,100)==[]
    assert state.shortfalls=={0}
