from Stragety.RedisQMT.CrossAssetRotation.ETFRotation_v10_OpeningRangeConfirmation import (
    confirmed_execution,
)


def test_high_only_touch_and_last_unexecutable_close_cannot_trigger():
    high = [10, 11, 12, 12, 13]
    close = [10, 10, 11, 10, 12]
    assert confirmed_execution(high, close, [1] * 5, [True] * 5, 2, 5) is None


def test_only_next_minute_after_completed_breakout():
    high = [10, 11, 12, 12, 13]
    close = [10, 10, 11, 12, 12]
    assert confirmed_execution(high, close, [1] * 5, [True] * 5, 2, 5) == 4


def test_halt_in_anchor_window_or_zero_volume_confirmation():
    high = [10, 10, 12, 12]
    close = [10, 10, 12, 12]
    assert confirmed_execution(high, close, [1] * 4, [False, True, True, True], 2, 4) is None
    assert confirmed_execution(high, close, [1, 1, 0, 1], [True] * 4, 2, 4) is None
