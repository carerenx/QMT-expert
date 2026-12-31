from copy import deepcopy

import pandas as pd

from Stragety.ArchiveRotation.diagnose_forecast_drift import growth_bucket, selections, summarize


def record(growth='100'):
    return dict(source_file='original.pdf', checks={'period': True},
                fiscal_period='2021Q1', comparison_period='2020Q1',
                table_positive_base_growth_verified=True, distinct_table_terms=1, is_revision=False,
                table_terms=[dict(terms=dict(profit_state='positive_profit', previous_profit_yuan='10',
                                            positive_base_growth_verified=True, literal_growth_low_pct=growth))])


def test_growth_requires_positive_base_and_consistent_period():
    assert growth_bucket(record('100')) == 'high_growth'
    assert growth_bucket(record('99.99')) == 'ordinary_growth'
    assert growth_bucket(record('-1')) is None
    for key, value in [('checks', {'period': False}), ('is_revision', True), ('distinct_table_terms', 2),
                       ('comparison_period', '2019Q1')]:
        changed = record()
        changed[key] = value
        assert growth_bucket(changed) is None
    changed = record()
    changed['table_terms'][0]['terms']['previous_profit_yuan'] = '-10'
    assert growth_bucket(changed) is None


def fixture():
    days = pd.bdate_range('2021-01-04', periods=80).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame(dict(day=days, code='sz002000', close=10., trading=1,
                              risk_warning=0, turnover_proxy=200_000.))
    group = dict(code='002000', publication_day=int(days[60]), decision_day=int(days[61]),
                 ready_day=int(days[62]), source_files=['original.pdf'], same_day_ambiguous=False,
                 revision_or_supplement=False)
    return panel, group


def test_single_entry_and_later_unknown_update_does_not_rewrite_past():
    panel, group = fixture()
    later = deepcopy(group)
    later.update(publication_day=int(panel.day.iloc[63]), decision_day=int(panel.day.iloc[64]),
                 ready_day=int(panel.day.iloc[65]), source_files=['unparsed_revision.pdf'],
                 revision_or_supplement=True)
    masks, counts, _ = selections(panel, [group, later], [record()])
    assert masks['high_growth'].to_numpy().sum() == 1
    assert masks['high_growth'].at[group['decision_day'], 'sz002000']
    assert counts['first_observed_issuer_groups'] == 1


def test_new_unknown_group_available_before_entry_blocks_old_favourable():
    panel, group = fixture()
    later = deepcopy(group)
    later.update(publication_day=group['publication_day'] + 1, source_files=['unknown.pdf'])
    masks, counts, _ = selections(panel, [group, later], [record()])
    assert not masks['high_growth'].any().any()
    assert counts['superseded_before_entry'] == 1


def test_same_day_ambiguity_and_incomplete_warmup_block_entries():
    panel, group = fixture()
    group['same_day_ambiguous'] = True
    masks, _, _ = selections(panel, [group], [record()])
    assert not masks['high_growth'].any().any()
    group['same_day_ambiguous'] = False
    panel.loc[30, 'close'] = float('nan')
    masks, counts, _ = selections(panel, [group], [record()])
    assert not masks['high_growth'].any().any()
    assert counts['market_eligibility_failed'] == 1


def test_summary_retains_unknown_cash_and_date_weighting():
    import numpy as np
    mask = pd.DataFrame(True, index=[20210401, 20210402], columns=['sz002000', 'sz002001'])
    report = summarize(np.array([[-.2, np.nan], [.1, 0.]]), mask,
                       dict(finite_labels=3, mature_decisions=4))
    assert np.isclose(report['daily_equal_weight_mean'], -.075)
    assert np.isclose(report['event_mean'], -1 / 30)
    assert report['finite_fraction'] == .75
    assert report['events'][1]['return_on_budget'] is None
    assert report['events'][3]['return_on_budget'] == 0
