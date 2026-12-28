import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0705_PeakAge import PeakAge


def test_tenth_close_is_first_eligible_and_anchor_is_kept():
    rule = PeakAge()
    assert rule.close(200, 0, True, True, 200) == (True, 200)
    for _ in range(9):
        assert rule.close(175, 200, True, True, 200) == (True, 200)
    assert rule.close(175, 200, True, True, 200) == (False, 200)
    assert rule.signals == [(10, 10, .125)]
    assert rule.close(170, 200, False, False, 200) == (False, 200)
    assert rule.close(201, 200, False, True, 0) == (True, 0)
    assert rule.age == 0 and len(rule.signals) == 1


@pytest.mark.parametrize('high', [200, 210])
def test_retest_or_new_high_resets_count(high):
    rule = PeakAge(wait=2)
    rule.close(180, 200, True, True, 200)
    rule.close(high, 200, True, True, high)
    assert rule.close(.87*high, high, True, True, high) == (True, high)
    assert rule.close(.87*high, high, True, True, high) == (False, high)


def test_unarmed_and_original_exit_are_unchanged():
    rule = PeakAge(wait=0)
    for price in (100, 85, 80):
        assert rule.close(price, 0, True, True, 0) == (True, 0)
    assert rule.close(160, 200, True, False, 200) == (False, 200)
    assert not rule.signals


def test_shallow_loss_never_forces_exit():
    rule = PeakAge(wait=2)
    for _ in range(5):
        assert rule.close(175.01, 200, True, True, 200) == (True, 200)
    assert rule.close(175, 200, True, True, 200) == (False, 200)


def test_cooldown_counts_sessions_including_flat_days_without_blocking_original_exit():
    rule = PeakAge(wait=1, cooldown=3)
    assert rule.close(175, 200, True, True, 200) == (False, 200)
    rule.close(201, 200, False, True, 0)
    rule.close(250, 0, True, True, 250)
    assert rule.close(215, 250, True, True, 250) == (True, 250)
    assert rule.close(215, 250, True, True, 250) == (False, 250)
    assert rule.close(200, 250, True, False, 250) == (False, 250)
    assert [s[0] for s in rule.signals] == [0, 4]
