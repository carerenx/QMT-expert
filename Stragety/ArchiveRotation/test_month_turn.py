import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.diagnose_month_turn import selections, summarize
from Stragety.ArchiveRotation.ArchiveRotation_v31_MonthTurn import features


def fixture():
    days = pd.bdate_range('2020-01-02', '2020-06-15').strftime('%Y%m%d').astype(int)
    return pd.DataFrame([(day, f'sz{2000 + symbol:06d}', 10., 0, 200_000 + symbol * 1000, 1)
                         for day in days for symbol in range(10)],
                        columns=['day', 'code', 'close', 'risk_warning', 'turnover_proxy', 'trading'])


def test_month_end_entry_is_selected_at_previous_close_and_warmup_is_in_scope():
    low, flags = selections(fixture())
    assert flags.at[20200330]
    assert not flags.at[20200331]
    assert low.at[20200330, 'sz002000']
    assert low.loc[20200330].sum() == 3
    assert not low.iloc[:59].any().any()
    assert low.iloc[59].any()
    assert not flags.iloc[-1]  # Final decision has no following entry session.
    # The fixture's calendar contains no exchange holidays: the fourth next
    # session after March31 is April6. No same-day T+1 exit is permitted.
    entry = low.index.get_loc(20200331)
    assert low.index[entry + 4] == 20200406


def test_future_prices_do_not_change_past_selection_and_early_data_are_rejected():
    panel = fixture()
    low, flags = selections(panel)
    changed = panel.copy()
    changed.loc[changed.day.ge(20200401), 'close'] = .01
    after, flags_after = selections(changed)
    pd.testing.assert_frame_equal(low.loc[:20200331], after.loc[:20200331])
    pd.testing.assert_series_equal(flags, flags_after)
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        selections(panel)


def test_summary_preserves_cash_zeros_unknowns_entry_year_and_immature_tail():
    days = pd.Index([20201230, 20201231, 20210104, 20210105, 20210106, 20210107, 20210108])
    selected = pd.DataFrame(True, index=days, columns=['a', 'b'])
    flags = pd.Series([True, False, False, False, False, False, False], index=days)
    labels = np.full((7, 2), np.nan)
    labels[0] = [0., .02]
    labels[1] = [-.01, np.nan]
    reports, passed = summarize(labels, selected, flags)
    signal = reports['month_turn']
    control = reports['other_dates']
    assert signal['daily_equal_weight_mean'] == pytest.approx(.01)
    assert signal['daily_means'] == {'20201231': pytest.approx(.01)}
    assert signal['yearly_dates'] == {'2020': 1}
    assert control['finite_fraction'] == .5
    assert control['yearly_dates'] == {'2021': 1}
    assert control['mature_decisions'] == 2
    assert not passed


def test_portfolio_window_matches_event_timing_and_same_selection_pool():
    panel = fixture()
    low, _ = selections(panel)
    score, gates = features(panel)
    pd.testing.assert_frame_equal(score.notna(), low)
    gate = gates['month_turn']
    # Decisions are used the following morning, not at the current close.
    assert gate.at[20200327] == 0
    assert gate.loc[[20200330, 20200331, 20200401, 20200402]].eq(1).all()
    assert gate.at[20200403] == 0  # April6 morning is liquidation.
    assert gates['calendar_control'].eq(1).all()
    assert gate.iloc[-4:].eq(0).all()
    changed = panel.copy()
    changed.loc[changed.day.ge(20200401), 'turnover_proxy'] *= 20
    later_score, later_gates = features(changed)
    pd.testing.assert_frame_equal(score.loc[:20200331], later_score.loc[:20200331])
    pd.testing.assert_series_equal(gate, later_gates['month_turn'])
