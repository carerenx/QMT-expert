from dataclasses import replace

import pandas as pd
import pytest

from Stragety.ArchiveRotation.distribution_book import Distribution, DistributionBook
from Stragety.ArchiveRotation.execution import Rule, order_quantity, replay


def distribution():
    return Distribution('sh600000', 20200102, 20200103, 20200106, 20200109, 20200108,
                        .2, .4, 7., 'verified-test-source')


def test_entitlements_survive_sales_and_assets_wait_for_payment_and_listing():
    book = DistributionBook([distribution()], 20200102)
    holding = {'sh600000': 100}
    marks = {'sh600000': 10.}
    book.record_close(20200103, holding, {'sh600000': 1})
    assert book.open_session(20200106, holding, marks) == 0
    assert holding == {'sh600000': 100}
    assert marks['sh600000'] == 7
    assert 100 * marks['sh600000'] + book.asset_value(marks) == 1000
    holding.clear()
    assert book.open_session(20200107, holding, marks) == 0
    assert book.asset_value(marks) == 300
    assert book.pending_codes == {'sh600000'}
    opened = {}
    assert book.open_session(20200108, holding, marks, opened) == 0
    assert holding == {'sh600000': 40}
    assert opened == {'sh600000': 1}
    assert book.asset_value(marks) == 20
    assert not book.pending_codes
    assert book.open_session(20200109, holding, marks) == 0
    assert book.asset_value(marks) == 20
    assert book.open_session(20200110, holding, marks) == 20
    assert book.asset_value(marks) == 0


def test_new_purchase_after_record_date_cannot_receive_previous_entitlements():
    book = DistributionBook([distribution()], 20200102)
    book.record_close(20200103, {})
    holding = {'sh600000': 100}
    marks = {'sh600000': 10.}
    assert book.open_session(20200106, holding, marks) == 0
    assert book.asset_value(marks) == 0
    assert book.open_session(20200109, holding, marks) == 0
    assert holding['sh600000'] == 100
    assert not book.entries


def test_source_payment_on_record_day_never_funds_record_or_ex_day_orders():
    event = replace(distribution(), cash_payment_day=20200103, capital_transfer_per_share=0,
                    share_listing_day=None, ex_reference=9.8)
    book = DistributionBook([event], 20200102)
    holding = {'sh600000': 100}
    marks = {'sh600000': 10.}
    assert book.open_session(20200103, holding, marks) == 0
    book.record_close(20200103, holding)
    assert book.open_session(20200106, holding, marks) == 0
    assert book.asset_value(marks) == 20
    assert book.open_session(20200107, holding, marks) == 20
    with pytest.raises(ValueError, match='timeline'):
        replace(event, cash_payment_day=20200102)


def test_missing_snapshot_and_fractional_allocation_are_not_guessed():
    book = DistributionBook([distribution()], 20200102)
    with pytest.raises(ValueError, match='missing record'):
        book.open_session(20200106, {}, {})
    book = DistributionBook([replace(distribution(), capital_transfer_per_share=.48)], 20200102)
    book.record_close(20200103, {'sh600000': 101})
    with pytest.raises(ValueError, match='fractional'):
        book.open_session(20200106, {'sh600000': 101}, {'sh600000': 10})
    with pytest.raises(ValueError, match='20200101'):
        replace(distribution(), announcement_day=20191231)


@pytest.mark.parametrize('scenario,allocated', [('floor', 123), ('ceiling', 124)])
def test_explicit_fractional_scenarios_preserve_receivable_and_listing(scenario, allocated):
    book = DistributionBook([distribution()], 20200102, fractional_allocation=scenario)
    holding = {'sh600000': 308}
    marks = {'sh600000': 10.}
    book.record_close(20200103, holding)
    book.open_session(20200106, holding, marks)
    assert holding['sh600000'] == 308
    assert book.pending_shares('sh600000') == allocated
    assert book.entries[-1]['new_shares'] == allocated
    assert book.entries[-1]['unrounded_new_shares'] == '123.2'
    assert book.entries[-1]['actual_fractional_allocation_verified'] is False
    book.open_session(20200108, holding, marks)
    assert holding['sh600000'] == 308 + allocated
    assert book.pending_shares('sh600000') == 0


def test_independent_audit_rejects_missing_or_mismatched_fractional_assumptions():
    from decimal import Decimal
    from Stragety.ArchiveRotation.audit_distribution_account import allocated_shares
    movement = dict(new_shares=123, unrounded_new_shares='123.2',
                    fractional_allocation_scenario='floor', actual_fractional_allocation_verified=False)
    assert allocated_shares(Decimal('123.2'), movement, 'floor') == 123
    for changed, scenario in [(movement, 'reject'), (movement, 'ceiling'),
                              (dict(movement, new_shares=124), 'floor'),
                              (dict(movement, unrounded_new_shares='123.4'), 'floor'),
                              (dict(movement, actual_fractional_allocation_verified=True), 'floor')]:
        with pytest.raises(ValueError):
            allocated_shares(Decimal('123.2'), changed, scenario)


def test_main_board_odd_lot_full_sale_respects_realized_capacity():
    assert order_quantity('sh600000', 36, True, 36) == 36
    assert order_quantity('sh600000', 35, True, 36) == 0
    assert order_quantity('sh600000', 136, True, 136) == 136
    assert order_quantity('sh600000', 100, True, 136) == 100
    assert order_quantity('sh600000', 36, False) == 0


def account_fixture():
    dates = [20200102, 20200103, 20200106, 20200107, 20200108, 20200109, 20200110]
    panel = pd.DataFrame([
        dict(day=day, code=code, open=price, high=price, low=price, close=price,
             previous_close=10 if code == 'sh600000' and day <= 20200106 else price,
             execution_preclose=price, trading=1, risk_warning=0,
             open_932=price, open_933=price, high_931=price, low_932=price,
             volume_931=10_000, volume_932=10_000, volume_933=10_000)
        for day in dates for code, price in [('sh600000', 10. if day < 20200106 else 7.), ('sh600001', 2.)]
    ])
    scores = pd.DataFrame({'sh600000': [1.] + [float('nan')] * 6,
                           'sh600001': [float('nan')] + [1.] * 6}, index=dates)
    return panel, scores, pd.Series(1., index=dates)


def test_replay_reserves_share_receivable_slot_and_sells_only_after_listing():
    panel, scores, breadth = account_fixture()
    result, nav, orders = replay(panel, scores, breadth, 20200102, 20200110,
                                  Rule('test', 'score', 1, 1, 0), 1010, 0, False,
                                  distribution_events=[distribution()])
    first_new_buy = orders.loc[orders.code.eq('sh600001')].day.min()
    assert first_new_buy == 20200108
    assert orders.loc[orders.signed_shares.eq(-40), 'day'].tolist() == [20200108]
    assert nav.equity.min() > 975
    assert result['taxes_settled'] is False
    assert result['terminal_receivable_assets'] == 0
    assert [row['day'] for row in result['distributions'] if row['kind'] == 'scheduled_gross_payment'] == [20200110]


def test_replay_rejects_unknown_reference_change_when_distribution_mode_is_enabled():
    panel, scores, breadth = account_fixture()
    with pytest.raises(ValueError, match='uncovered held reference change'):
        replay(panel, scores, breadth, 20200102, 20200109, Rule('test', 'score', 1, 1, 0),
               1010, 0, False, distribution_events=[])


def test_replay_cannot_fund_new_order_with_unavailable_cash_distribution():
    panel, scores, breadth = account_fixture()
    price_fields = ['open', 'high', 'low', 'close', 'execution_preclose', 'open_932',
                    'open_933', 'high_931', 'low_932']
    panel.loc[panel.code.eq('sh600001'), price_fields + ['previous_close']] = 9.8
    panel.loc[panel.code.eq('sh600000') & panel.day.ge(20200106), price_fields] = 9.8
    panel.loc[panel.code.eq('sh600000') & panel.day.gt(20200106), 'previous_close'] = 9.8
    event = replace(distribution(), capital_transfer_per_share=0, share_listing_day=None, ex_reference=9.8)
    _, _, orders = replay(panel, scores, breadth, 20200102, 20200110,
                           Rule('test', 'score', 1, 1, 0), 1010, 0, False,
                           distribution_events=[event])
    assert orders.loc[orders.code.eq('sh600001'), 'day'].tolist() == [20200110]


def test_equal_weight_trim_counts_pending_shares_but_sells_only_delivered_inventory():
    panel, scores, breadth = account_fixture()
    scores['sh600000'] = 1.
    scores['sh600001'] = float('nan')
    prices = {20200106: (4.9, 5.3), 20200107: (5.3, 5.8),
              20200108: (5.8, 5.8), 20200109: (5.8, 5.8), 20200110: (5.8, 5.8)}
    for day, (opening, close) in prices.items():
        mask = panel.code.eq('sh600000') & panel.day.eq(day)
        panel.loc[mask, ['open', 'low', 'execution_preclose', 'open_932', 'open_933', 'high_931', 'low_932']] = opening
        panel.loc[mask, ['high', 'close']] = close
        if day > 20200106:
            panel.loc[mask, 'previous_close'] = opening
    event = replace(distribution(), capital_transfer_per_share=1., ex_reference=4.9,
                    share_listing_day=20200109)
    result, _, orders = replay(panel, scores, breadth, 20200102, 20200108,
                                Rule('equal', 'score', 2, 1, 0, retention_rank=36,
                                     replenish=True, trim_excess_fraction=0.),
                                20_020, 0, False, distribution_events=[event])
    assert orders.loc[orders.signed_shares.lt(0), ['day', 'signed_shares']].values.tolist() == [[20200108, -100]]
    assert result['terminal_receivable_assets'] > 5000
    assert all(row['kind'] != 'scheduled_shares_listed' for row in result['distributions'])


def test_minute_repricing_preserves_cash_and_pending_stock_rights_after_sale():
    import numpy as np
    from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES
    from Stragety.ArchiveRotation.verify_minute_drawdown import reprice

    panel, scores, breadth = account_fixture()
    result, nav, orders = replay(panel, scores, breadth, 20200102, 20200110,
                                  Rule('test', 'score', 1, 1, 0), 1010, 0, False,
                                  distribution_events=[distribution()])
    marks = {(row.day, row.code): np.full(len(REGULAR_MINUTES), row.close)
             for row in panel.itertuples(index=False)}
    report = reprice(nav, orders, set(), marks, 1010, result['distributions'])
    assert report['final_equity'] == pytest.approx(nav.equity.iloc[-1])
    assert report['marked_sessions'] == len(nav)
    baseline_drawdown = report['minute_max_drawdown']
    # Original shares have been sold; the unlisted 40-share entitlement still fluctuates.
    marks[20200107, 'sh600000'][100] = 0.01
    stressed = reprice(nav, orders, set(), marks, 1010, result['distributions'])
    assert stressed['minute_max_drawdown'] > baseline_drawdown + 0.15
    assert stressed['drawdown_minute'][0] == 20200107


def test_minute_repricing_rejects_inconsistent_distribution_payment():
    import numpy as np
    from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES
    from Stragety.ArchiveRotation.verify_minute_drawdown import reprice

    panel, scores, breadth = account_fixture()
    result, nav, orders = replay(panel, scores, breadth, 20200102, 20200110,
                                  Rule('test', 'score', 1, 1, 0), 1010, 0, False,
                                  distribution_events=[distribution()])
    marks = {(row.day, row.code): np.full(len(REGULAR_MINUTES), row.close)
             for row in panel.itertuples(index=False)}
    events = [dict(event) for event in result['distributions']]
    next(event for event in events if event['kind'] == 'scheduled_gross_payment')['cash'] += 1
    with pytest.raises(ValueError, match='cash distribution differs'):
        reprice(nav, orders, set(), marks, 1010, events)
