import pandas as pd
import pytest

from Stragety.ArchiveRotation.audit_held_minute_coverage import audit


def test_active_missing_minutes_differ_from_confirmed_suspension_and_writeoff():
    nav = pd.DataFrame({'day': [20200102, 20200103, 20200106]})
    orders = pd.DataFrame([(20200102, 'sh600000', 100)],
                          columns=['day', 'code', 'signed_shares'])
    result = {'missing_writeoffs': [[20200106, 'sh600000', 100]]}
    report = audit(nav, orders, result, {(20200102, 'sh600000')},
                   {(20200103, 'sh600000'): 1, (20200106, 'sh600000'): 0})
    assert report['required_asset_stock_days'] == 3
    assert report['verified_minute_stock_days'] == 1
    assert report['confirmed_suspension_stock_days'] == 1
    assert report['missing'] == [dict(day=20200103, code='sh600000',
                                      reason='active_without_verified_minutes')]
    assert report['complete_for_held_minute_marking'] is False


def test_pending_shares_require_marks_after_original_stock_has_been_sold():
    nav = pd.DataFrame({'day': [20200102, 20200103, 20200106, 20200107]})
    orders = pd.DataFrame([(20200102, 'sh600000', 100), (20200103, 'sh600000', -100)],
                          columns=['day', 'code', 'signed_shares'])
    result = dict(missing_writeoffs=[], distributions=[
        dict(day=20200103, code='sh600000', ex_day=20200103, kind='ex_rights', new_shares=40),
        dict(day=20200107, code='sh600000', ex_day=20200103, kind='scheduled_shares_listed', shares=40)])
    quotes = {(day, 'sh600000') for day in (20200102, 20200103, 20200107)}
    report = audit(nav, orders, result, quotes, {(20200106, 'sh600000'): 1})
    assert report['required_asset_stock_days'] == 4
    assert report['missing'][0]['day'] == 20200106
    assert report['unresolved_stock_days'] == 1


def test_missing_reference_is_not_treated_as_suspension_and_old_data_rejected():
    nav = pd.DataFrame({'day': [20200102, 20200103]})
    orders = pd.DataFrame([(20200102, 'sh600000', 100), (20200103, 'sh600000', -100)],
                          columns=['day', 'code', 'signed_shares'])
    report = audit(nav, orders, dict(missing_writeoffs=[]), {(20200102, 'sh600000')}, {})
    assert report['missing'][0]['reason'] == 'missing_daily_status'
    nav.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        audit(nav, orders, dict(missing_writeoffs=[]), set(), {})
