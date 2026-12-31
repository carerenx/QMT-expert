import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v29_BoardLiquidity import features as frozen_features
from Stragety.ArchiveRotation.ArchiveRotation_v30_EntryCapacity import features
from Stragety.ArchiveRotation.execution import Rule, replay


def panel_fixture():
    days = [20200102, 20200103, 20200106, 20200107, 20200108]
    rows = [dict(day=day, code=code, close=2., open=2., high=2., low=2., previous_close=2.,
                 execution_preclose=2., risk_warning=0, trading=1, open_932=2., open_933=2.,
                 high_931=2., low_932=2., volume_931=50, volume_932=50, volume_933=50)
            for day in days for code in ('sh600000', 'sh600001')]
    scores = pd.DataFrame({'sh600000': 1., 'sh600001': .5}, index=days)
    return pd.DataFrame(rows), scores, pd.Series(1., index=days)


def test_filter_selects_next_rank_but_preserves_retention_and_refill():
    panel, scores, gate = panel_fixture()
    mask = pd.DataFrame(False, index=scores.index, columns=scores.columns)
    mask.loc[20200102, 'sh600001'] = True
    result, nav, orders = replay(panel, scores, gate, 20200102, 20200108,
        Rule('capacity', 'score', 1, 1, 0, retention_rank=3, replenish=True), 1010, 0, False,
        new_entry_allowed=mask)
    assert orders.code.unique().tolist() == ['sh600001']
    assert orders.signed_shares.tolist() == [100, 100, 100, 100]
    assert result['new_entries_filtered_by_prior_signal'] is True
    assert nav.cash.min() >= 0


def test_pending_unfilled_entry_rechecks_completed_prior_day_mask():
    panel, scores, gate = panel_fixture()
    panel.loc[panel.day.eq(20200103), ['volume_932', 'volume_933']] = 0
    mask = pd.DataFrame(False, index=scores.index, columns=scores.columns)
    mask.loc[20200102, 'sh600000'] = True
    _, _, orders = replay(panel, scores, gate, 20200102, 20200108,
        Rule('capacity', 'score', 1, 5, 0, replenish=True), 1010, 0, False, new_entry_allowed=mask)
    assert orders.empty
    with pytest.raises(ValueError, match='align'):
        replay(panel, scores, gate, 20200102, 20200108, Rule('bad', 'score', 1, 5, 0),
               1010, 0, False, new_entry_allowed=mask.iloc[1:])


def test_capacity_features_preserve_original_ranking_gate_and_causality():
    days = pd.bdate_range('2020-01-01', periods=90).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([dict(day=day, code=f'sh600{number:03}', close=10 + i * .001,
                              execution_preclose=10 + (i - 1) * .001, risk_warning=0, trading=1,
                              turnover_proxy=60_000 + number, float_value_proxy=1_000_000,
                              volume_932=50 if number else 49, volume_933=100)
                          for i, day in enumerate(days) for number in range(10)])
    score, gate, mask = features(panel)
    original_score, original_gates = frozen_features(panel)
    pd.testing.assert_frame_equal(score, original_score)
    pd.testing.assert_series_equal(gate, original_gates['migration_ma20'])
    assert not mask.iloc[:19].to_numpy().any()
    assert mask.iloc[-1, 1:].all() and not mask.iloc[-1, 0]
    changed = panel.copy()
    cutoff = days[70]
    changed.loc[changed.day.gt(cutoff), ['close', 'volume_932']] = np.nan
    new_score, new_gate, new_mask = features(changed)
    pd.testing.assert_frame_equal(score.loc[:cutoff], new_score.loc[:cutoff])
    pd.testing.assert_series_equal(gate.loc[:cutoff], new_gate.loc[:cutoff])
    pd.testing.assert_frame_equal(mask.loc[:cutoff], new_mask.loc[:cutoff])
