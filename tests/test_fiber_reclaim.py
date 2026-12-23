from Stragety.MiniQMT_Stragety.DayT.DayT_v0689_Reclaim import Reclaim, overlay


def test_overlay_respects_deadline_and_original_next_exit():
    state = [2, 0, 0, 0, 0, 2, 0]
    closes = [125, 100, 90, 100, 95, 126, 95]
    assert overlay(state, closes, 2) == [2, 0, 0, 2, 2, 2, 0]
    assert overlay(state, closes, 1) == state
    assert overlay(state[:3], closes[:3]) == state[:3]


def test_dip_then_reclaim_required_and_reset():
    rule = Reclaim(.10)
    assert rule.close(100, 125, True, False, 125) == (False, 125)
    assert rule.close(101, 125, False, False, 125) == (False, 125)
    assert rule.close(90, 125, False, False, 125) == (False, 125)
    assert rule.close(99, 125, False, False, 125) == (False, 125)
    assert rule.close(100, 125, False, False, 125) == (True, 0)
    rule.close(80, 100, True, False, 100)
    assert rule.close(81, 100, False, False, 100) == (False, 100)
    assert rule.entries == 1


def test_normal_recovery_takes_precedence():
    rule = Reclaim(.10)
    rule.close(100, 125, True, False, 125)
    rule.close(80, 125, False, False, 125)
    assert rule.close(126, 125, False, True, 0) == (True, 0)
    assert rule.entries == 0
