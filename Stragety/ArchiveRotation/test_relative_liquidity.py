import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v25_RelativeLiquidity import features


def fixture():
    days = pd.bdate_range('2020-01-01', periods=100).strftime('%Y%m%d').astype(int)
    rows = []
    for number in range(10):
        for offset, day in enumerate(days):
            amount = 100_000 + 10_000 * number
            if number == 1 and offset >= 60:
                amount = 60_000
            rows.append((day, f'sh{600000 + number}', 10., 10., 0, amount, 10_000_000., 1))
    return pd.DataFrame(rows, columns=['day', 'code', 'close', 'execution_preclose',
                                       'risk_warning', 'turnover_proxy', 'float_value_proxy', 'trading'])


def test_relative_ranking_uses_disjoint_windows_and_common_warmup():
    scores, _, _ = features(fixture())
    for frame in scores.values():
        assert frame.iloc[:64].isna().all().all()
    assert scores['control'].iloc[64].idxmax() == 'sh600000'
    assert scores['drought'].iloc[64].idxmax() == 'sh600001'
    assert scores['drought'].iloc[64]['sh600001'] == pytest.approx(-60_000 / 110_000)
    assert scores['control'].notna().equals(scores['drought'].notna())


def test_relative_inputs_after_cutoff_cannot_change_prior_signals_or_gate():
    panel = fixture()
    cut = sorted(panel.day.unique())[80]
    scores, gate, _ = features(panel)
    panel.loc[panel.day.ge(cut), 'turnover_proxy'] *= 3
    panel.loc[panel.day.ge(cut), 'close'] *= 1.1
    changed, changed_gate, _ = features(panel)
    for name in scores:
        pd.testing.assert_frame_equal(scores[name].loc[lambda x: x.index < cut],
                                      changed[name].loc[lambda x: x.index < cut])
    pd.testing.assert_series_equal(gate.loc[lambda x: x.index < cut],
                                   changed_gate.loc[lambda x: x.index < cut])


def test_relative_ranking_excludes_risk_warning_and_rejects_pre2020_inputs():
    panel = fixture()
    panel.loc[panel.code.eq('sh600000'), 'risk_warning'] = 1
    scores, _, _ = features(panel)
    assert scores['drought']['sh600000'].isna().all()
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        features(panel)
