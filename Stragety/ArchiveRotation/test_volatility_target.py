import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v27_VolatilityTarget import volatility_weights
from Stragety.ArchiveRotation.execution import Rule, replay


def fixture():
    days = pd.Index([20200102, 20200103, 20200106, 20200107])
    panel = pd.DataFrame([dict(day=day, code='sh600000', open=10., close=10., previous_close=10.,
                               execution_preclose=10., trading=1, risk_warning=0,
                               open_932=10., open_933=10., high_931=10., low_932=10.,
                               volume_931=100000., volume_932=100000., volume_933=100000.) for day in days])
    score = pd.DataFrame(1., index=days, columns=['sh600000'])
    rule = Rule('test', 'turnover', 1, 5, 0, retention_rank=1, replenish=True, trim_excess_fraction=0.)
    return days, panel, score, rule


def run(exposure, panel=None):
    days, default_panel, score, rule = fixture()
    return replay(default_panel if panel is None else panel, score, pd.Series(1., index=days),
                  days[0], days[-1], rule, 10000., 10, False, target_exposure=exposure)


def test_full_exposure_is_identical_to_legacy_execution():
    days, _, _, _ = fixture()
    legacy = run(None)
    explicit = run(pd.Series(1., index=days))
    assert legacy[0] == explicit[0]
    pd.testing.assert_frame_equal(legacy[1], explicit[1])
    pd.testing.assert_frame_equal(legacy[2], explicit[2])


def test_prior_target_controls_sizing_and_zero_target_sells_without_same_day_rebuy():
    days, _, _, _ = fixture()
    exposure = pd.Series([.5, 0, 0, 1], index=days)
    _, nav, orders = run(exposure)
    assert orders.day.tolist() == [days[1], days[2]]
    assert orders.signed_shares.tolist() == [400, -400]
    assert (nav.cash >= 0).all()
    assert nav.cash.iloc[-1] == nav.equity.iloc[-1]


def test_target_cut_does_not_invent_liquidity_and_retries_unsold_inventory():
    days, panel, _, _ = fixture()
    panel.loc[panel.day.ge(days[2]), 'volume_931'] = 50.
    _, nav, orders = run(pd.Series([.5, 0, 0, 0], index=days), panel)
    assert orders.signed_shares.tolist() == [400, -100, -100]
    assert nav.equity.iloc[-1] - nav.cash.iloc[-1] == pytest.approx(200 * 10)


@pytest.mark.parametrize('bad', [[1, 1, np.nan, 1], [1, -1, 1, 1], [1, 1.1, 1, 1]])
def test_invalid_exposure_fails_instead_of_becoming_leverage_or_unknown_cash(bad):
    days, _, _, _ = fixture()
    with pytest.raises(ValueError):
        run(pd.Series(bad, index=days))


def test_twenty_complete_returns_capped_inverse_volatility_and_zero_volatility():
    days = pd.bdate_range('2020-01-02', periods=45).strftime('%Y%m%d').astype(int)
    values = pd.Series(np.tile([-.03, .03], 23)[:45], index=days)
    weights, volatility = volatility_weights(values)
    assert weights['volatility_target20'].iloc[:19].eq(0).all()
    assert weights['volatility_target20'].iloc[19] == pytest.approx(.20 / (.03 * np.sqrt(20 / 19 * 252)))
    assert weights['volatility_control'].iloc[19:].eq(1).all()
    changed = values.copy()
    changed.iloc[30:] *= 5
    after, _ = volatility_weights(changed)
    pd.testing.assert_series_equal(weights['volatility_target20'].iloc[:30], after['volatility_target20'].iloc[:30])
    flat, _ = volatility_weights(values * 0)
    assert flat['volatility_target20'].iloc[19:].eq(1).all()
    assert volatility.iloc[19] > .20
