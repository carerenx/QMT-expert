import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.diagnose_residual_reversal import selections, summarize


def fixture():
    days = pd.bdate_range('2020-01-02', periods=85).strftime('%Y%m%d').astype(int)
    market = .004 * np.sin(np.arange(len(days)))
    rows = []
    for symbol in range(100):
        price = 20.
        for offset, day in enumerate(days):
            previous = price
            movement = market[offset]
            if symbol == 0 and offset == 75:
                movement -= .08
            price *= np.exp(movement)
            rows.append((day, f'sz{symbol + 2000:06d}', price, previous, 0, 200_000 + symbol * 1000, 1))
    return pd.DataFrame(rows, columns=['day', 'code', 'close', 'execution_preclose',
                                       'risk_warning', 'turnover_proxy', 'trading'])


def test_residual_shock_selected_and_sixty_five_in_scope_returns_required():
    panel = fixture()
    masks, residual = selections(panel)
    assert not masks['low_turnover_control'].iloc[:65].any().any()
    assert masks['low_turnover_control'].iloc[65].any()
    assert residual.iloc[75]['sz002000'] == pytest.approx(-.08)
    assert masks['residual_decline'].iloc[75]['sz002000']
    assert not (masks['residual_decline'] & ~masks['low_turnover_control']).any().any()


def test_future_prices_cannot_change_earlier_residual_or_selection():
    panel = fixture()
    masks, residual = selections(panel)
    changed = panel.copy()
    start = sorted(panel.day.unique())[77]
    changed.loc[changed.day.ge(start), 'close'] *= 2
    masks_after, residual_after = selections(changed)
    pd.testing.assert_frame_equal(residual.iloc[:77], residual_after.iloc[:77])
    for name in masks:
        pd.testing.assert_frame_equal(masks[name].iloc[:77], masks_after[name].iloc[:77])


def test_first_day_old_reference_does_not_affect_features_and_st_is_excluded():
    panel = fixture()
    masks, residual = selections(panel)
    first = panel.day.min()
    changed = panel.copy()
    changed.loc[changed.day.eq(first), 'execution_preclose'] *= 4
    masks_after, residual_after = selections(changed)
    pd.testing.assert_frame_equal(residual, residual_after)
    for name in masks:
        pd.testing.assert_frame_equal(masks[name], masks_after[name])
    panel.loc[panel.code.eq('sz002000'), 'risk_warning'] = 1
    masks, _ = selections(panel)
    assert not masks['low_turnover_control']['sz002000'].any()


def test_missing_history_is_not_filled_and_pre2020_input_rejected():
    panel = fixture()
    day = sorted(panel.day.unique())[35]
    panel.loc[panel.day.eq(day) & panel.code.eq('sz002000'), 'close'] = np.nan
    masks, _ = selections(panel)
    assert not masks['low_turnover_control']['sz002000'].any()
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        selections(panel)


def test_event_summary_keeps_no_entry_zero_and_does_not_fill_unknowns():
    selected = pd.DataFrame(True, index=[20201231, 20210104], columns=['a', 'b'])
    report = summarize(np.array([[.02, np.nan], [0., -.02]]), selected,
                       dict(finite_labels=3, mature_decisions=4))
    assert report['daily_equal_weight_mean'] == pytest.approx(.005)
    assert report['yearly_daily_means'] == {'2020': .02, '2021': -.01}
    assert report['finite_fraction'] == .75
