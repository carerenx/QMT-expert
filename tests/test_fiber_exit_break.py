import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0688_ExitBreak import ExitBreak


def test_current_close_and_future_excluded_from_low():
    policy = ExitBreak(pd.Series([90]*59+[80, 60]), 20)
    assert policy.close(80, 100, True, False, 100) == (False, 100)
    assert policy.deferred == 0


def test_deferral_then_hard_exit():
    policy = ExitBreak(pd.Series([70]*58+[80, 80, 75]), 20)
    assert policy.close(80, 100, True, False, 100) == (True, 100)
    assert policy.close(75, 100, True, False, 100) == (False, 100)
    assert policy.deferred == 1


def test_equal_low_and_reentry():
    policy = ExitBreak(pd.Series([80]*60+[101]), 20)
    assert policy.close(80, 100, True, False, 100) == (True, 100)
    assert policy.close(101, 100, False, True, 0) == (True, 0)
