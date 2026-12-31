from copy import deepcopy

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.diagnose_first_repurchase import block_interval, selections, summarize


def fixture():
    days = pd.bdate_range('2021-01-04', periods=80).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([dict(day=day, code=code, close=10., trading=1, risk_warning=0, turnover_proxy=200_000.)
                          for day in days for code in ('sz002000', 'sz002001')])
    group = dict(code='002000', publication_day=int(days[60]), decision_day=int(days[61]),
                 ready_day=int(days[62]), source_files=['first.pdf'], same_day_ambiguous=False,
                 revision_or_supplement=False)
    record = dict(source_file='first.pdf', source_verified=True)
    return panel, group, record


def test_unresolved_first_group_cannot_be_replaced_by_later_favourable_original():
    panel, group, record = fixture()
    later = deepcopy(group)
    later.update(publication_day=int(panel.day.unique()[65]), decision_day=int(panel.day.unique()[66]),
                 ready_day=int(panel.day.unique()[67]), source_files=['later.pdf'])
    record['source_verified'] = False
    masks, counts, _ = selections(panel, [group, later], [record, dict(source_file='later.pdf', source_verified=True)])
    assert not masks['repurchase_first'].to_numpy().any()
    assert counts['first_observed_issuer_year_groups'] == 1
    assert counts['first_execution_terms_unresolved'] == 1


def test_market_control_uses_only_signal_dates_and_future_groups_do_not_change_entry():
    panel, group, record = fixture()
    masks, counts, _ = selections(panel, [group], [record])
    assert masks['repurchase_first'].to_numpy().sum() == 1
    assert masks['market_control'].to_numpy().sum() == 2
    assert masks['market_control'].loc[group['decision_day']].all()
    later = deepcopy(group)
    later.update(publication_day=int(panel.day.unique()[65]), decision_day=int(panel.day.unique()[66]),
                 ready_day=int(panel.day.unique()[67]), source_files=['unknown.pdf'], revision_or_supplement=True)
    changed = panel.copy()
    changed.loc[changed.day.gt(group['decision_day']), 'close'] = 1.
    after, _, _ = selections(changed, [group, later], [record])
    for name in masks:
        pd.testing.assert_frame_equal(masks[name].loc[:group['decision_day']], after[name].loc[:group['decision_day']])
    update = deepcopy(group)
    update.update(publication_day=group['publication_day'] + 1, source_files=['unparsed.pdf'])
    blocked, count, _ = selections(panel, [group, update], [record])
    assert not blocked['repurchase_first'].to_numpy().any()
    assert count['superseded_before_entry'] == 1


def test_twenty_day_maturity_does_not_turn_tail_events_into_unknown_losses():
    days = pd.bdate_range('2021-01-04', periods=30).strftime('%Y%m%d').astype(int)
    mask = pd.DataFrame(True, index=days, columns=['sz002000'])
    labels = np.full((30, 1), np.nan)
    labels[:9] = .01
    report = summarize(labels, mask, dict(finite_labels=9, mature_decisions=9))
    assert report['mature_events_by_signal_year'] == {'2021': 9}
    assert report['immature_decisions'] == 21
    assert report['finite_fraction'] == 1.


def test_block_resampling_preserves_sparse_event_means_and_is_reproducible():
    days = pd.bdate_range('2021-01-04', periods=60).strftime('%Y%m%d').astype(int).tolist()
    values = {str(day): .02 for day in days[::3]}
    first = block_interval(values, days)
    assert first == block_interval(values, days)
    np.testing.assert_allclose(first['percentile95'], [.02, .02])
    assert first['finite_draws'] == 2000
