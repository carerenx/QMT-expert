import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0706_PeakTrim import PeakTrim


def order(policy, shares, planned=0):
    return policy.orders(0, [planned], [shares], [0], 100)[0]


@pytest.mark.parametrize('mode,shares,sell', [
    ('half', 100, 0), ('half', 300, 100), ('ceil', 300, 200),
    ('half', 600, 300), ('one', 600, 100), ('ceil', 100, 0),
])
def test_trigger_and_rounding(mode, shares, sell):
    policy = PeakTrim(mode)
    for _ in range(9):
        policy.close(87.5, 100, True, True, 100)
        assert order(policy, shares) == 0
    policy.close(87.51, 100, True, True, 100)
    assert order(policy, shares) == 0
    policy.close(87.5, 100, True, True, 100)
    assert order(policy, shares) == -sell


def test_partial_fill_retry_and_breakout():
    policy = PeakTrim()
    for _ in range(10):
        policy.close(87, 100, True, True, 100)
    assert order(policy, 600, 100) == -300
    policy.close(95, 100, True, True, 100)
    assert order(policy, 500) == -200
    policy.close(100, 100, True, True, 100)
    assert policy.age == 0
    assert order(policy, 300, 200) == 0
    for _ in range(10):
        policy.close(87, 100, True, True, 100)
        assert order(policy, 300, 100) == 0
    policy.close(101, 100, True, True, 101)
    assert order(policy, 300, 200) == 200


def test_full_exit_overrides_pending_trim():
    policy = PeakTrim()
    for _ in range(10):
        policy.close(87, 100, True, True, 100)
    assert order(policy, 400) == -200
    assert policy.close(82.5, 100, True, False, 100) == (False, 100)
    assert order(policy, 400, -400) == -400
    policy.close(50, 100, False, True, 0)
    assert order(policy, 0, 600) == 600
