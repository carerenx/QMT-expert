from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.execution import Rule, replay
from Stragety.ArchiveRotation.execution_labels import event_return, marked_labels


def bar(price=10., volume=10_000):
    return SimpleNamespace(code='sh600000', close=price, execution_preclose=price, trading=1,
                           risk_warning=0, open_932=price, open_933=price,
                           high_931=price, low_932=price,
                           volume_931=volume, volume_932=volume, volume_933=volume)


def test_full_exit_accounts_for_lots_unused_cash_and_date_specific_fees():
    result, bought, sold = event_return(bar(), bar(11), 11, 20200102, 20200103, 10_000, 0)
    assert bought == sold == 900
    # Entry fee 5.18, sale fee 15.098; the uninvested 994.82 stays cash.
    assert result == pytest.approx((10_879.722 / 10_000) - 1)


def test_partial_exit_keeps_unsold_shares_at_terminal_mark():
    result, bought, sold = event_return(bar(), bar(10.2, 100), 9.3,
                                        20200102, 20200103, 10_000, 0)
    assert (bought, sold) == (900, 200)
    assert result == pytest.approx(9537.7392 / 10_000 - 1)
    assert result < 0  # Selling all shares at the quoted exit would hide this loss.


def test_known_no_entry_is_cash_and_untradeable_exit_still_has_inventory_risk():
    entry = bar()
    entry.volume_933 = 0
    assert event_return(entry, None, np.nan, 20200102, 20200103, 10_000) == (0., 0, 0)
    result, bought, sold = event_return(bar(), None, 9.5, 20200102, 20200103, 10_000, 0)
    assert (bought, sold) == (900, 0)
    assert result == pytest.approx(9544.82 / 10_000 - 1)
    with pytest.raises(ValueError):
        event_return(bar(), bar(), 10, 20191231, 20200103, 10_000)


def test_entry_uses_replay_cash_reserve_and_rejects_new_risk_warning():
    assert event_return(bar(99.86), None, 100, 20200102, 20200103, 10_000, 0) == (0., 0, 0)
    entry = bar()
    entry.risk_warning = 1
    assert event_return(entry, None, 10, 20200102, 20200103, 10_000) == (0., 0, 0)


@pytest.mark.parametrize('capacity_volume, terminal', [(10_000, 10.2), (100, 9.3)])
def test_event_cash_and_inventory_match_shared_replay(capacity_volume, terminal):
    days = [20200102, 20200103, 20200106]
    entry = bar()
    entry.close = 10.2
    exit_bar = bar(10.2, capacity_volume)
    exit_bar.close = terminal
    panel = pd.DataFrame([dict(day=day, open=quote.open_932, previous_close=previous, **vars(quote))
                          for day, quote, previous in [(days[0], bar(), 10),
                                                       (days[1], entry, 10), (days[2], exit_bar, 10.2)]])
    scores = pd.DataFrame({'sh600000': [1., np.nan, np.nan]}, index=days)
    _, nav, orders = replay(panel, scores, pd.Series(1., index=days), days[0], days[-1],
                             Rule('event', 'score', 1, 1, 0), 10_000, 0, False)
    result, bought, sold = event_return(entry, exit_bar, terminal, days[1], days[2], 10_000, 0)
    assert result == pytest.approx(nav.equity.iloc[-1] / 10_000 - 1)
    assert orders.signed_shares.tolist() == [bought, -sold]


def fixture(suspended=True):
    days = [20200102, 20200103, 20200106, 20200107]
    panel = pd.DataFrame([dict(day=day, **vars(bar())) for day in days if day != days[2]])
    reference = pd.DataFrame([dict(day=day, code='sh600000', trading=0 if i == 2 and suspended else 1,
                                   risk_warning=0, daily_ref_close=10., execution_preclose=10.)
                              for i, day in enumerate(days)])
    selected = pd.DataFrame({'sh600000': [True, False, False, False]}, index=days)
    return panel, reference, selected


def test_known_suspension_and_unknown_active_gap_are_not_equivalent():
    labels, counts = marked_labels(*fixture(), holding=1, budget=10_000)
    assert np.isfinite(labels[0, 0]) and labels[0, 0] < 0
    assert counts['no_exit_marked'] == 1
    labels, counts = marked_labels(*fixture(suspended=False), holding=1, budget=10_000)
    assert np.isnan(labels[0, 0])
    assert counts['unresolved_held_minutes'] == 1


def test_reference_change_after_buy_remains_unresolved_instead_of_zero_loss():
    panel, reference, selected = fixture(suspended=False)
    terminal = dict(day=20200106, **vars(bar(9.5)))
    panel = pd.concat([panel, pd.DataFrame([terminal])], ignore_index=True)
    reference.loc[reference.day.ge(20200106), ['daily_ref_close', 'execution_preclose']] = 9.5
    labels, counts = marked_labels(panel, reference, selected, holding=1)
    assert np.isnan(labels[0, 0])
    assert counts['unresolved_reference_change'] == 1


def test_reference_change_before_entry_does_not_create_old_share_rights():
    panel, reference, selected = fixture(suspended=False)
    panel = pd.concat([panel, pd.DataFrame([dict(day=20200106, **vars(bar()))])], ignore_index=True)
    reference.loc[reference.day.eq(20200102), 'daily_ref_close'] = 10.5
    labels, counts = marked_labels(panel, reference, selected, holding=1)
    assert np.isfinite(labels[0, 0])
    assert counts.get('unresolved_reference_change', 0) == 0
