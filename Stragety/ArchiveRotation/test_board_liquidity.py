import sys

import pandas as pd
import pytest

from Stragety.ArchiveRotation import ArchiveRotation_v29_BoardLiquidity as strategy
from Stragety.ArchiveRotation.ArchiveRotation_v18_LiquidityRegime import features as original_features


def fixture():
    days = pd.bdate_range('2020-01-02', periods=90).strftime('%Y%m%d').astype(int)
    rows = []
    for symbol in range(10):
        for offset, day in enumerate(days):
            close = 10. * 1.001 ** offset
            rows.append(dict(day=day, code=f'sz{300001 + symbol}', trading=1, close=close,
                             execution_preclose=close / 1.001, risk_warning=0,
                             turnover_proxy=50_000 + symbol * 10_000, float_value_proxy=1000000.))
    return pd.DataFrame(rows)


def test_migration_uses_the_original_score_and_gate_without_retuning():
    panel = fixture()
    score, gates = strategy.features(panel)
    original, original_gates, _ = original_features(panel)
    pd.testing.assert_frame_equal(score, original)
    pd.testing.assert_series_equal(gates['migration_equal'], original_gates['equal_control'])
    pd.testing.assert_series_equal(gates['migration_ma20'], original_gates['cohort_ma20'])
    assert score.iloc[:59].isna().all().all()


def test_first_old_reference_and_future_data_cannot_change_previous_signals():
    panel = fixture()
    score, gates = strategy.features(panel)
    panel.loc[panel.day.eq(panel.day.min()), 'execution_preclose'] *= 10
    changed, new_gates = strategy.features(panel)
    pd.testing.assert_frame_equal(score, changed)
    for name in gates:
        pd.testing.assert_series_equal(gates[name], new_gates[name])
    cutoff = sorted(panel.day.unique())[80]
    panel.loc[panel.day.ge(cutoff), 'close'] *= .5
    changed, new_gates = strategy.features(panel)
    pd.testing.assert_frame_equal(score.iloc[:80], changed.iloc[:80])
    for name in gates:
        pd.testing.assert_series_equal(gates[name].iloc[:80], new_gates[name].iloc[:80])


def test_rights_mode_requires_original_sources_before_data_access(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['strategy', '--root', 'unused', '--board', 'growth',
                                     '--phase', 'rights', '--output', 'unused'])
    monkeypatch.setattr(strategy, 'load_panel', lambda *args: pytest.fail('data read before source guard'))
    with pytest.raises(SystemExit) as error:
        strategy.main()
    assert error.value.code == 2
