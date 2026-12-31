from decimal import Decimal

import pandas as pd
import pytest

from Stragety.ArchiveRotation.audit_dividend_cash_tax import audit_cash_tax
from Stragety.ArchiveRotation.audit_tax_position_episodes import audit_position_episodes


def fixture():
    nav = pd.DataFrame({'day': [20200102, 20200103, 20200106, 20200107, 20200108, 20200109,
                                20200110, 20200113, 20200114, 20200115]})
    orders = pd.DataFrame([(20200102, 'sh600000', 100), (20200107, 'sh600000', -100),
                           (20200108, 'sh600000', 100), (20200109, 'sh600000', -140),
                           (20200110, 'sh600000', 100), (20200115, 'sh600000', -100)],
                          columns=['day', 'code', 'signed_shares'])
    movements = [dict(day=20200106, code='sh600000', kind='ex_rights', ex_day=20200106,
                      recorded_shares=100, gross_cash=10., new_shares=40),
                 dict(day=20200114, code='sh600000', kind='ex_rights', ex_day=20200114,
                      recorded_shares=100, gross_cash=20., new_shares=0)]
    candidates = [dict(code='sh600000', record_day=20200103, ex_day=20200106, gross_cash_per_share=.1),
                  dict(code='sh600000', record_day=20200113, ex_day=20200114, gross_cash_per_share=.2)]
    return nav, orders, movements, candidates


def test_pending_stock_rights_prevent_premature_reset_and_future_cash_only_episode_resumes():
    nav, orders, movements, candidates = fixture()
    original = orders.copy()
    old = audit_cash_tax(nav, orders, movements, candidates)
    result = audit_position_episodes(nav, orders, movements, candidates)
    assert Decimal(old['known_assessed_tax_unrounded']) == 0
    assert Decimal(result['known_assessed_tax_unrounded']) == 4
    assert Decimal(result['quarantined_gross_cash']) == 10
    assert Decimal(result['cash_tax_upper_bound_unrounded']) == 6
    assert len(result['holding_episodes']) == 2
    assert result['quarantined_episodes'][0]['flat_day'] == 20200109
    assert result['charges'][0]['acquired'] == 20200110
    assert result['charges'][0]['holding_episode'] == 2
    pd.testing.assert_frame_equal(original, orders)
    assert result['stock_tax_acquisition_dates_inferred'] is False
    assert result['after_tax_performance_verified'] is False


def test_all_cash_episodes_preserve_fifo_totals_and_daily_net_round_trip():
    nav, orders, movements, candidates = fixture()
    orders.loc[3, 'signed_shares'] = -100
    movements[0]['new_shares'] = 0
    extra = pd.DataFrame([(20200113, 'sh600000', -100), (20200113, 'sh600000', 100)], columns=orders.columns)
    orders = pd.concat([orders, extra], ignore_index=True)
    old = audit_cash_tax(nav, orders, movements, candidates)
    result = audit_position_episodes(nav, orders, movements, candidates)
    for key in ('known_assessed_tax_unrounded', 'eligible_gross_cash', 'unsold_lot_dividend_income'):
        assert result[key] == old[key]
    assert not result['quarantined_episodes']
    assert [row['acquired'] for row in result['charges']] == [row['acquired'] for row in old['charges']]


def test_invalid_ownership_or_duplicate_source_is_rejected():
    nav, orders, movements, candidates = fixture()
    orders.loc[0, 'signed_shares'] = -100
    with pytest.raises(ValueError, match='empty position'):
        audit_position_episodes(nav, orders, movements, candidates)
    with pytest.raises(ValueError, match='ambiguous source'):
        audit_position_episodes(*fixture()[:3], candidates + [candidates[0]])
