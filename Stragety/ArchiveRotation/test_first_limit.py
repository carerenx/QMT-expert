import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.diagnose_first_limit import selections, summarize


def fixture(event_offsets=(64, 65, 86)):
    days = pd.bdate_range('2020-01-02', periods=95).strftime('%Y%m%d').astype(int)
    rows = []
    price = 9.95
    for offset, day in enumerate(days):
        prior = price
        if offset in event_offsets:
            price = np.floor(prior * 1.1 * 100 + .500000001) / 100
        rows.append((day, 'sh600000', price, prior, 0, 200_000., 1))
    return pd.DataFrame(rows, columns=['day', 'code', 'close', 'execution_preclose',
                                       'risk_warning', 'turnover_proxy', 'trading'])


def test_first_limit_uses_rounding_and_prior_twenty_sessions_excluding_current():
    panel = fixture()
    groups = selections(panel)
    assert panel.close.iloc[64] == 10.95
    assert groups['first'].to_numpy().nonzero()[0].tolist() == [64, 86]
    assert groups['repeat'].to_numpy().nonzero()[0].tolist() == [65]
    assert not (groups['first'] & groups['repeat']).any().any()


def test_first_limit_does_not_admit_stocks_before_sixty_complete_closes():
    groups = selections(fixture((30, 64, 65, 86)))
    assert not groups['first'].iloc[30].any()
    assert groups['first'].iloc[64].any()


def test_first_limit_future_data_does_not_change_past_and_exclusions_are_enforced():
    panel = fixture()
    cut = panel.day.iloc[80]
    original = selections(panel)
    panel.loc[panel.day.ge(cut), 'close'] *= 2
    changed = selections(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[lambda x: x.index < cut],
                                      changed[name].loc[lambda x: x.index < cut])
    panel['risk_warning'] = 1
    assert not selections(panel)['first'].any().any()
    panel['code'] = 'sz300001'
    with pytest.raises(ValueError, match='main-board'):
        selections(panel)
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError, match='20200101'):
        selections(panel)


def test_event_summary_includes_no_fill_cash_and_keeps_unknown_decisions_unresolved():
    days = pd.Index([20200102, 20200103, 20210104])
    selected = pd.DataFrame(True, index=days, columns=['a', 'b'])
    labels = np.array([[.02, 0.], [np.nan, np.nan], [-.01, 0.]])
    report = summarize(labels, selected, dict(mature_decisions=6, finite_labels=4))
    assert report['signal_days'] == 2
    assert report['daily_equal_weight_event_mean'] == pytest.approx(.0025)
    assert report['mean_event_return_by_signal_year'] == {'2020': .01, '2021': -.005}
    assert report['finite_decision_fraction'] == pytest.approx(4 / 6)
