import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v26_CohortRecovery import recovery_gates


def returns(drop=-.02, bounce=.02):
    days = pd.bdate_range('2020-01-02', periods=50).strftime('%Y%m%d').astype(int)
    values = np.zeros(50)
    values[30:35] = drop
    values[35] = bounce
    return pd.Series(values, index=days)


def test_recovery_window_uses_completed_prior_decline_and_expires_after_five_signals():
    gates, diagnostic = recovery_gates(returns())
    assert diagnostic.trigger.to_numpy().nonzero()[0].tolist() == [35]
    assert diagnostic.prior_five_return.iloc[35] == pytest.approx(.98 ** 5 - 1)
    assert gates['recovery_only'].to_numpy().nonzero()[0].tolist() == list(range(35, 40))
    assert (gates['recovery_combined'] >= gates['recovery_control']).all()
    assert gates['recovery_combined'].iloc[35] == 1
    assert gates['recovery_control'].iloc[35] == 0


@pytest.mark.parametrize('drop,bounce', [(-.005, .02), (-.02, .005), (-.02, .30)])
def test_recovery_requires_deep_prior_decline_clear_bounce_and_trend_still_off(drop, bounce):
    gates, _ = recovery_gates(returns(drop, bounce))
    assert gates['recovery_only'].eq(0).all()


def test_repeated_triggers_extend_from_latest_completed_signal():
    values = returns(drop=-.04)
    values.iloc[36] = .02
    gates, diagnostic = recovery_gates(values)
    assert diagnostic.trigger.iloc[35:37].all()
    assert gates['recovery_only'].iloc[40] == 1
    assert gates['recovery_only'].iloc[41] == 0


def test_future_returns_cannot_change_past_gates_and_old_dates_are_rejected():
    values = returns()
    original, _ = recovery_gates(values)
    values.iloc[40:] = -.05
    changed, _ = recovery_gates(values)
    for name in original:
        pd.testing.assert_series_equal(original[name].iloc[:40], changed[name].iloc[:40])
    values.index = [20191231] + values.index.tolist()[1:]
    with pytest.raises(ValueError):
        recovery_gates(values)
