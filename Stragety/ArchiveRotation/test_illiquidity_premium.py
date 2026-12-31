import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v28_IlliquidityPremium import features
from Stragety.ArchiveRotation.verify_distribution_notices import named_cash_terms
from Stragety.ArchiveRotation.parse_distribution_candidates import standard_candidate


def fixture():
    days = pd.bdate_range('2020-01-02', periods=85).strftime('%Y%m%d').astype(int)
    rows = []
    for symbol in range(100):
        price = 20.
        movement = .01 if symbol == 0 else .001
        for day in days:
            previous = price
            price *= 1 + movement
            rows.append((day, f'sh{600000 + symbol}', price, previous, 0,
                         50_000 + symbol * 1000, 1_000_000., 1))
    return pd.DataFrame(rows, columns=['day', 'code', 'close', 'execution_preclose', 'risk_warning',
                                       'turnover_proxy', 'float_value_proxy', 'trading'])


def test_impact_formula_uses_rmb_units_and_same_pool_with_sixty_closes():
    scores, gate, diagnostic = features(fixture())
    assert scores['impact'].iloc[-1]['sh600000'] == pytest.approx(.01 / 5_000_000)
    assert scores['impact'].iloc[-1]['sh600001'] == pytest.approx(.001 / 5_100_000)
    assert scores['impact'].iloc[-1].idxmax() == 'sh600000'
    assert scores['control'].iloc[:59].isna().all().all()
    pd.testing.assert_frame_equal(scores['impact'].notna(), scores['control'].notna())
    assert diagnostic.pool_size.iloc[-1] == 30
    assert gate.iloc[-1] == 1


def test_bad_impact_day_is_not_filled_or_left_only_in_control_pool():
    panel = fixture()
    day = sorted(panel.day.unique())[65]
    panel.loc[panel.day.eq(day) & panel.code.eq('sh600000'), 'turnover_proxy'] = 0
    scores, _, _ = features(panel)
    assert pd.isna(scores['impact'].iloc[-1]['sh600000'])
    assert pd.isna(scores['control'].iloc[-1]['sh600000'])


def test_future_prices_cannot_change_past_scores_or_gate_and_first_old_reference_is_unused():
    panel = fixture()
    original, gate, _ = features(panel)
    first = panel.day.min()
    panel.loc[panel.day.eq(first), 'execution_preclose'] *= 4
    changed, changed_gate, _ = features(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name], changed[name])
    pd.testing.assert_series_equal(gate, changed_gate)
    cutoff = sorted(panel.day.unique())[75]
    panel.loc[panel.day.ge(cutoff), 'close'] *= 2
    changed, changed_gate, _ = features(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name].iloc[:75], changed[name].iloc[:75])
    pd.testing.assert_series_equal(gate.iloc[:75], changed_gate.iloc[:75])


def test_exchange_reference_adjustment_does_not_create_fake_price_impact():
    panel = fixture()
    original, gate, _ = features(panel)
    last = panel.day.max()
    panel.loc[panel.day.eq(last), ['close', 'execution_preclose']] *= .5
    changed, changed_gate, _ = features(panel)
    pd.testing.assert_frame_equal(original['impact'], changed['impact'])
    pd.testing.assert_series_equal(gate, changed_gate)


def test_st_is_not_eligible_and_pre2020_data_rejected():
    panel = fixture()
    panel.loc[panel.code.eq('sh600000'), 'risk_warning'] = 1
    scores, _, _ = features(panel)
    assert scores['impact']['sh600000'].isna().all()
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        features(panel)


def test_explicit_gross_cash_wording_and_complete_2020_dates():
    section = lambda text: '二、本次实施的利润分配方案' + text + '三、分红派息日期'
    assert named_cash_terms(section('每10股派发现金红利0.80元人民币(含税)')) == .08
    assert named_cash_terms(section('每10股派发现金红利0.80元(含税)')) == .08
    for text in ('每10股派发现金红利0.72元人民币(扣税后)',
                 '每10股派发现金红利0.80元人民币(含税)每10股派发现金红利1.00元人民币(含税)'):
        with pytest.raises(ValueError):
            named_cash_terms(section(text))
    notice = dict(code='000715', announcement_date='2020-06-22', url='test', file='test.pdf', sha256='test')
    pages = ['证券代码：000715 二、本次实施的利润分配方案每10股派发现金红利0.80元人民币（含税）。'
             '本年度公司资本公积金不转增股本。三、分红派息日期股权登记日：2020年6月30日 '
             '除息日：2020年7月1日 现金红利将于2020年7月1日发放。']
    event = standard_candidate(notice, pages)
    assert event['gross_cash_per_share'] == .08
    assert event['ex_day'] == event['cash_payment_day'] == 20200701
    assert event['capital_transfer_per_share'] == 0


def test_proposed_amount_is_not_mixed_with_actual_implementation_section():
    text = ('一、原方案每10股派发现金红利6元(含税)'
            '二、本次权益分派方案每10股派5.999975元人民币现金(含税)三、分红派息日期')
    assert named_cash_terms(text) == 5.999975 / 10
    with pytest.raises(ValueError):
        named_cash_terms('一、原方案每10股派发现金红利6元(含税)三、其他事项')
