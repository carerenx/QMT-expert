import pytest
import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.distribution_book import Distribution
from Stragety.ArchiveRotation.execution import Rule, replay
from Stragety.ArchiveRotation.execution_labels import marked_labels, scheduled_cash_rights

from Stragety.ArchiveRotation.verify_distribution_notices import verify_terms


def test_cash_only_complete_scheme_requires_explicit_special_review():
    event = dict(code='sz002555', source_format='sz_cash_reference_scheme', record_day=20210817,
                 ex_day=20210818, cash_payment_day=20210818, share_listing_day=None,
                 capital_transfer_per_share=0, gross_cash_per_share=.2, reference_cash_per_share=.1985299)
    text = ('证券代码：002555 一、权益分派方案 每10股派2.000000元人民币现金（含税）'
            '二、股权登记日与除权除息日 股权登记日为：2021年8月17日 除权除息日为：2021年8月18日 '
            '现金红利将于2021年8月18日 除权除息价格=股权登记日收盘价-0.1985299元/股')
    verify_terms(event, [text])
    for changed in (dict(event, source_format='sz_cash_reference'), dict(event, gross_cash_per_share=.1985299)):
        with pytest.raises(ValueError):
            verify_terms(changed, [text])
    with pytest.raises(ValueError):
        verify_terms(event, [text + '每10股送红股1股'])


def test_a_share_dates_reference_and_currency_cannot_be_taken_from_b_share_section():
    event = dict(code='sz000581', source_format='sz_a_cash_reference', record_day=20220609,
                 ex_day=20220610, cash_payment_day=20220610, share_listing_day=None,
                 capital_transfer_per_share=0, gross_cash_per_share=1.6, reference_cash_per_share=1.594265)
    text = ('证券代码：000581 200581 每10股派16.00元人民币现金（含税）'
            '实施权益分派前后公司A股总股本保持不变 '
            'B股股权登记日为：2022年6月14日，除权除息日为：2022年6月15日 '
            'B股股东现金红利将于2022年6月14日 '
            'A股股权登记日为：2022年6月9日，除权除息日为：2022年6月10日 '
            'A股股东现金红利将于2022年6月10日 '
            'A股除权除息价格=股权登记日收盘价-1.594265元/股 '
            'B股除权除息价格=最后交易日B股收盘价-港币1.859816元/股')
    verify_terms(event, [text])
    for changed in (dict(event, record_day=20220614), dict(event, cash_payment_day=20220614),
                    dict(event, reference_cash_per_share=1.859816), dict(event, gross_cash_per_share=1.859816)):
        with pytest.raises(ValueError):
            verify_terms(changed, [text])


def cash_fixture():
    days = [20200102, 20200103, 20200106, 20200107, 20200108]
    rows = []
    for day in days:
        price = 10. if day < 20200106 else 9.
        rows.append(dict(day=day, code='sz002000', close=price, open=price, high=price, low=price,
                         previous_close=10 if day <= 20200106 else price, execution_preclose=price,
                         trading=1, risk_warning=0, open_932=price, open_933=price,
                         high_931=price, low_932=price, volume_931=10000, volume_932=10000, volume_933=10000))
    panel = pd.DataFrame(rows)
    reference = panel[['day', 'code', 'trading', 'risk_warning', 'execution_preclose']].copy()
    reference['daily_ref_close'] = panel.close
    selected = pd.DataFrame(False, index=days, columns=['sz002000'])
    selected.iloc[0, 0] = True
    event = Distribution('sz002000', 20200102, 20200103, 20200106, 20200110, None, 1., 0., 9., 'test-original')
    return panel, reference, selected, event


def test_cash_labels_match_finite_account_and_count_unpaid_receivable_after_sale():
    panel, reference, selected, event = cash_fixture()
    old, before = marked_labels(panel, reference, selected, holding=2, budget=1010)
    assert np.isnan(old[0, 0]) and before['unresolved_reference_change'] == 1
    labels, counts = marked_labels(panel, reference, selected, holding=2, budget=1010, cash_distributions=[event])
    scores = pd.DataFrame({'sz002000': [1., 1., np.nan, np.nan, np.nan]}, index=selected.index)
    result, nav, orders = replay(panel, scores, pd.Series(1., index=selected.index), 20200102, 20200107,
        Rule('cash', 'score', 1, 1, 0), 1010, 10, False, distribution_events=[event])
    assert labels[0, 0] == pytest.approx(nav.equity.iloc[-1] / 1010 - 1, abs=1e-7)
    assert counts['finite_labels'] == 1
    assert counts['cash_rights_labels'][0]['gross_cash_asset'] == 100
    assert result['terminal_receivable_assets'] == 100
    assert orders.signed_shares.tolist() == [100, -100]
    assert not any(row['kind'] == 'scheduled_gross_payment' for row in result['distributions'])


def test_known_cash_never_masks_uncovered_actions_or_missing_active_minutes():
    panel, reference, selected, event = cash_fixture()
    changed = reference.copy()
    changed.loc[changed.day.eq(20200107), 'execution_preclose'] = 8.
    labels, counts = marked_labels(panel, changed, selected, holding=2, budget=1010, cash_distributions=[event])
    assert np.isnan(labels[0, 0]) and counts['unresolved_reference_change'] == 1
    missing = panel.loc[panel.day.ne(20200106)]
    labels, counts = marked_labels(missing, reference, selected, holding=2, budget=1010, cash_distributions=[event])
    assert np.isnan(labels[0, 0]) and counts['unresolved_held_minutes'] == 1


def test_cash_rights_need_record_inventory_and_do_not_claim_stock_distributions():
    from dataclasses import replace
    _, _, _, event = cash_fixture()
    value, entries = scheduled_cash_rights([event], [20200106, 20200107], 'sz002000', 100, 100)
    assert value == 0 and not entries
    with pytest.raises(ValueError, match='stock distributions'):
        scheduled_cash_rights([replace(event, capital_transfer_per_share=.4, share_listing_day=20200107)],
                              [20200103, 20200106, 20200107], 'sz002000', 100, 100)
