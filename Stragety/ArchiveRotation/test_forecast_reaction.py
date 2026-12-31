from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.diagnose_forecast_reaction import growth_bucket, observed_response, selections


def record():
    return dict(source_file='original.pdf', checks={'period': True}, fiscal_period='2021Q1',
                comparison_period='2020Q1', table_positive_base_growth_verified=True,
                distinct_table_terms=1, is_revision=False,
                table_terms=[dict(terms=dict(profit_state='positive_profit', previous_profit_yuan='10',
                                            positive_base_growth_verified=True, literal_growth_low_pct='100'))])


def fixture():
    days = pd.bdate_range('2021-01-04', periods=80).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([dict(day=day, code=code, close=10., execution_preclose=10.,
                               trading=1, risk_warning=0, turnover_proxy=200_000.)
                          for day in days for code in ('sz002000', 'sz002001', 'sz002002')])
    group = dict(code='002000', publication_day=int(days[60]), decision_day=int(days[61]),
                 ready_day=int(days[62]), source_files=['original.pdf'], same_day_ambiguous=False,
                 revision_or_supplement=False)
    return panel, group


def test_conservative_window_includes_publication_session_and_stops_before_entry():
    days = [20210409, 20210412, 20210413, 20210414]
    logs = pd.DataFrame({'sz002000': [.8, .02, -.03, 1.]}, index=days)
    market = pd.Series(0., index=days)
    assert observed_response(logs, market, 'sz002000', 20210412, 20210413) == pytest.approx(-.01)
    assert observed_response(logs, market, 'sz002000', 20210410, 20210412) == pytest.approx(.02)
    logs.loc[20210412, 'sz002000'] = np.nan
    assert observed_response(logs, market, 'sz002000', 20210412, 20210413) is None


def test_groups_partition_control_and_future_prices_cannot_change_entry():
    panel, group = fixture()
    masks, counts, _ = selections(panel, [group], [record()])
    assert masks['nonpositive_response'].at[group['decision_day'], 'sz002000']
    assert masks['all_positive_growth'].to_numpy().sum() == 1
    assert counts['nonpositive_response'] == 1
    changed = panel.copy()
    changed.loc[changed.day.gt(group['decision_day']), ['close', 'execution_preclose']] = 999.
    later, _, _ = selections(changed, [group], [record()])
    for name in masks:
        pd.testing.assert_frame_equal(masks[name], later[name])
    panel.loc[panel.day.eq(group['decision_day']) & panel.code.eq('sz002000'), 'close'] = 11.
    positive, _, _ = selections(panel, [group], [record()])
    assert positive['positive_response'].to_numpy().sum() == 1
    assert positive['nonpositive_response'].to_numpy().sum() == 0


def test_unknown_revision_ready_before_entry_blocks_old_forecast():
    panel, group = fixture()
    later = deepcopy(group)
    later.update(publication_day=group['publication_day'] + 1, source_files=['unknown.pdf'])
    masks, counts, _ = selections(panel, [group, later], [record()])
    assert not masks['all_positive_growth'].to_numpy().any()
    assert counts['superseded_before_entry'] == 1


def test_old_financial_comparison_and_pre2020_market_inputs_are_rejected():
    old = record()
    old['comparison_period'] = '2019Q1'
    assert growth_bucket(old) is None
    panel, group = fixture()
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError, match='20200101'):
        selections(panel, [group], [record()])
