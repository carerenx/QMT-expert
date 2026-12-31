from decimal import Decimal

import pandas as pd
import pytest

from Stragety.ArchiveRotation.audit_dividend_cash_tax import audit_cash_tax, cash_tax_rate


def test_tax_rate_keeps_exact_month_and_year_in_higher_bracket():
    assert cash_tax_rate(20200102, 20200202) == Decimal('.2')
    assert cash_tax_rate(20200102, 20200203) == Decimal('.1')
    assert cash_tax_rate(20200102, 20210102) == Decimal('.1')
    assert cash_tax_rate(20200102, 20210103) == 0
    with pytest.raises(ValueError):
        cash_tax_rate(20191231, 20200203)
    with pytest.raises(ValueError, match='disposal must follow'):
        cash_tax_rate(20200102, 20200102)


def test_month_end_follows_primary_example_but_missing_year_stays_unresolved():
    for acquired in (20210128, 20210129, 20210130, 20210131):
        assert cash_tax_rate(acquired, 20210228) == Decimal('.2')
        assert cash_tax_rate(acquired, 20210301) == Decimal('.1')
    assert cash_tax_rate(20200131, 20200229) == Decimal('.2')
    assert cash_tax_rate(20200131, 20200303) == Decimal('.1')
    assert cash_tax_rate(20240229, 20240329) == Decimal('.2')
    assert cash_tax_rate(20240229, 20240330) == Decimal('.1')
    with pytest.raises(ValueError, match='missing calendar anniversary'):
        cash_tax_rate(20200229, 20210301)
    assert cash_tax_rate(20200131, 20200401) == Decimal('.1')
    assert cash_tax_rate(20200131, 20210201) == 0


def fixture():
    nav = pd.DataFrame({'day': [20200102, 20200106, 20200107, 20200108, 20200110, 20200203]})
    orders = pd.DataFrame([
        (20200102, 'sh600000', 100), (20200106, 'sh600000', 200),
        (20200110, 'sh600000', 100), (20200203, 'sh600000', -150)],
        columns=['day', 'code', 'signed_shares'])
    movements = [dict(day=20200108, code='sh600000', kind='ex_rights', ex_day=20200108,
                      recorded_shares=300, gross_cash=30., new_shares=0)]
    candidates = [dict(code='sh600000', record_day=20200107, ex_day=20200108,
                       gross_cash_per_share=.1)]
    return nav, orders, movements, candidates


def test_fifo_partial_sale_and_post_record_purchase_conserve_cash_rights():
    report = audit_cash_tax(*fixture())
    assert Decimal(report['known_assessed_tax_unrounded']) == Decimal('2')
    assert Decimal(report['unsold_lot_dividend_income']) == Decimal('15')
    assert Decimal(report['cash_tax_upper_bound_unrounded']) == Decimal('5')
    assert [(row['acquired'], row['shares']) for row in report['charges']] == [
        (20200102, 100), (20200106, 50)]
    assert report['after_tax_performance_verified'] is False


def test_share_distributions_quarantine_entire_issuer_without_fabricated_lot_dates():
    nav, orders, movements, candidates = fixture()
    movements[0]['new_shares'] = 120
    report = audit_cash_tax(nav, orders, movements, candidates)
    assert report['quarantined_codes'] == ['sh600000']
    assert report['eligible_events'] == 0
    assert Decimal(report['quarantined_gross_cash']) == 30
    assert Decimal(report['cash_tax_upper_bound_unrounded']) == 6
    assert report['share_income_tax_verified'] is False


def test_record_snapshot_mismatch_and_excess_sale_are_rejected():
    nav, orders, movements, candidates = fixture()
    movements[0]['recorded_shares'] = 301
    with pytest.raises(ValueError, match='record-date rights disagree'):
        audit_cash_tax(nav, orders, movements, candidates)
    movements[0]['recorded_shares'] = 300
    orders.loc[3, 'signed_shares'] = -500
    with pytest.raises(ValueError, match='sale exceeds inventory'):
        audit_cash_tax(nav, orders, movements, candidates)


def test_resolved_month_end_income_is_assessed_at_known_rate():
    nav = pd.DataFrame({'day': [20200131, 20200203, 20200204, 20200303]})
    orders = pd.DataFrame([(20200131, 'sh600000', 100), (20200303, 'sh600000', -100)],
                          columns=['day', 'code', 'signed_shares'])
    events = [dict(day=20200204, code='sh600000', kind='ex_rights', ex_day=20200204,
                   recorded_shares=100, gross_cash=10., new_shares=0)]
    candidates = [dict(code='sh600000', record_day=20200203, ex_day=20200204,
                       gross_cash_per_share=.1)]
    report = audit_cash_tax(nav, orders, events, candidates)
    assert Decimal(report['known_assessed_tax_unrounded']) == 1
    assert Decimal(report['unresolved_calendar_income']) == 0
    assert Decimal(report['cash_tax_upper_bound_unrounded']) == 1


def test_unverified_leap_year_income_remains_separately_bounded():
    nav = pd.DataFrame({'day': [20240229, 20240304, 20240305, 20250303]})
    orders = pd.DataFrame([(20240229, 'sh600000', 100), (20250303, 'sh600000', -100)],
                          columns=['day', 'code', 'signed_shares'])
    events = [dict(day=20240305, code='sh600000', kind='ex_rights', ex_day=20240305,
                   recorded_shares=100, gross_cash=10., new_shares=0)]
    candidates = [dict(code='sh600000', record_day=20240304, ex_day=20240305, gross_cash_per_share=.1)]
    report = audit_cash_tax(nav, orders, events, candidates)
    assert Decimal(report['known_assessed_tax_unrounded']) == 0
    assert Decimal(report['unresolved_calendar_income']) == 10
    assert Decimal(report['cash_tax_upper_bound_unrounded']) == 2


@pytest.mark.parametrize('replacement', [100, 150, 50])
def test_same_day_round_trip_uses_only_net_change_for_tax_lots(replacement):
    nav = pd.DataFrame({'day': [20200102, 20200106, 20200107, 20200108, 20200203]})
    orders = pd.DataFrame([
        (20200102, 'sh600000', 200),
        (20200108, 'sh600000', -100), (20200108, 'sh600000', replacement),
        (20200203, 'sh600000', -(100 + replacement))],
        columns=['day', 'code', 'signed_shares'])
    events = [dict(day=20200107, code='sh600000', kind='ex_rights', ex_day=20200107,
                   recorded_shares=200, gross_cash=20., new_shares=0)]
    candidates = [dict(code='sh600000', record_day=20200106, ex_day=20200107,
                       gross_cash_per_share=.1)]
    report = audit_cash_tax(nav, orders, events, candidates)
    early_shares = max(100 - replacement, 0)
    assert [(row['day'], row['acquired'], row['shares']) for row in report['charges']] == (
        ([(20200108, 20200102, early_shares)] if early_shares else [])
        + [(20200203, 20200102, 200 - early_shares)])
    assert Decimal(report['known_assessed_tax_unrounded']) == (
        Decimal(early_shares) * Decimal('.02') + Decimal(200 - early_shares) * Decimal('.01'))
    assert Decimal(report['unsold_lot_dividend_income']) == 0


def test_record_date_rights_attach_to_net_new_shares_only():
    nav, orders, movements, candidates = fixture()
    orders = pd.concat([orders, pd.DataFrame([
        (20200107, 'sh600000', -100), (20200107, 'sh600000', 150)],
        columns=orders.columns)], ignore_index=True)
    movements[0]['recorded_shares'] = 350
    movements[0]['gross_cash'] = 35.
    report = audit_cash_tax(nav, orders, movements, candidates)
    assert Decimal(report['known_assessed_tax_unrounded']) == 2
    assert Decimal(report['unsold_lot_dividend_income']) == 20
