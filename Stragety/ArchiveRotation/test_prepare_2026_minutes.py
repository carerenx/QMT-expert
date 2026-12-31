import pandas as pd
import pytest

from Stragety.ArchiveRotation.prepare_2026_minutes import daily_checks, member_days


def test_member_dates_are_unique_ordered_2026_and_other_years_rejected_before_reading():
    assert list(member_days(['20260106.parquet', '20260105.parquet'])) == [20260105, 20260106]
    for names in ([], ['20191231.parquet'], ['20250102.parquet'], ['20270104.parquet'],
                  ['20260105.parquet', 'folder/20260105.parquet'], ['readme.txt']):
        with pytest.raises(ValueError):
            member_days(names)


def test_daily_checks_reject_unknown_status_inactive_mismatched_prices_and_share_units():
    bars = pd.DataFrame(dict(day=[20260105] * 5, code=list('abcde'), close=10., volume=100.))
    reference = pd.DataFrame(dict(day=[20260105] * 4, code=list('abcd'), daily_ref_close=[10, 10, 20, 10],
                                  daily_ref_shares=[10000, 10000, 10000, 100],
                                  trading=[1, 0, 1, 1], risk_warning=0))
    checks, accepted = daily_checks(bars, reference, pd.Series(0., index=list('abcde')))
    assert accepted.tolist() == [True, False, False, False, False]
    assert not checks.iloc[-1].reference_status_known
    assert not checks.iloc[1].reference_active
    assert not checks.iloc[2].close_matches
    assert not checks.iloc[3].shares_match


def test_auction_separation_reconciles_daily_total_without_inflating_regular_capacity():
    bars = pd.DataFrame(dict(day=[20260105], code=['a'], close=[10.], volume=[100.]))
    reference = pd.DataFrame(dict(day=[20260105], code=['a'], daily_ref_close=[10.],
                                  daily_ref_shares=[12000.], trading=[1], risk_warning=[0]))
    _, approved = daily_checks(bars, reference, pd.Series({'a': 2000.}))
    assert approved.tolist() == [True]
    assert bars.volume.tolist() == [100.]
    _, without_auction = daily_checks(bars, reference, pd.Series({'a': 0.}))
    assert without_auction.tolist() == [False]
    _, unknown_auction = daily_checks(bars, reference, pd.Series(dtype=float))
    assert unknown_auction.tolist() == [False]
