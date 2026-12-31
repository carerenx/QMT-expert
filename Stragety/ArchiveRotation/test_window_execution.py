from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.execution import Rule, execution_quote, replay
from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES
from Stragety.ArchiveRotation.verify_minute_drawdown import reprice


WINDOW = tuple((minute, True) for minute in range(932, 937)) + tuple(
    (minute, False) for minute in range(937, 941))


def fixture(prices=(10., 10., 10.)):
    days = pd.bdate_range('2020-01-02', periods=len(prices)).strftime('%Y%m%d').astype(int)
    rows = []
    for i, (day, price) in enumerate(zip(days, prices)):
        row = dict(day=day, code='sh600000', open=price, close=price,
                   previous_close=prices[max(0, i - 1)], execution_preclose=prices[max(0, i - 1)],
                   trading=1, risk_warning=0)
        for minute in range(931, 941):
            for field in ('open', 'high', 'low'):
                row[f'{field}_{minute}'] = price
            row[f'volume_{minute}'] = 50
        rows.append(row)
    return pd.DataFrame(rows), days


def test_explicit_canonical_schedule_preserves_legacy_account():
    panel, days = fixture()
    scores = pd.DataFrame({'sh600000': [1., np.nan, np.nan]}, index=days)
    args = (panel, scores, pd.Series(1., index=days), days[0], days[-1],
            Rule('test', 'score', 1, 1, 0), 10_000, 0, False)
    result, nav, orders = replay(*args)
    scheduled, other_nav, other_orders = replay(*args, execution_schedule=((932, True), (933, False)))
    pd.testing.assert_frame_equal(nav, other_nav)
    pd.testing.assert_frame_equal(orders, other_orders.drop(columns='minute'))
    assert scheduled['annualized'] == result['annualized']


def test_slices_respect_capacity_fees_and_full_sale_without_rebuying_same_day():
    panel, days = fixture()
    scores = pd.DataFrame({'sh600000': [1., np.nan, np.nan]}, index=days)
    _, nav, orders = replay(panel, scores, pd.Series(1., index=days), days[0], days[-1],
                             Rule('test', 'score', 1, 1, 0), 10_000, 0, False,
                             execution_schedule=WINDOW)
    buys = orders.loc[orders.signed_shares.gt(0)]
    sells = orders.loc[orders.signed_shares.lt(0)]
    assert buys.minute.tolist() == [937, 938, 939, 940]
    assert sells.minute.tolist() == [932, 933, 934, 935]
    assert buys.signed_shares.tolist() == [100] * 4
    assert sells.signed_shares.tolist() == [-100] * 4
    assert set(buys.day) == {days[1]} and set(sells.day) == {days[2]}
    assert orders.fee.ge(5).all()
    assert nav.equity.iloc[-1] == pytest.approx(10_000 - orders.fee.sum())


def test_trim_slices_do_not_repeat_the_original_parent_quantity():
    panel, days = fixture((10., 10.) + tuple(round(10 * 1.09 ** i, 2) for i in range(1, 19)))
    scores = pd.DataFrame({'sh600000': 1.}, index=days)
    _, nav, orders = replay(panel, scores, pd.Series(1., index=days), days[0], days[-1],
                             Rule('trim', 'score', 2, 1, 0, replenish=True, trim_excess_fraction=0.),
                             10_000, 0, False, execution_schedule=WINDOW)
    first_sale = orders.loc[orders.signed_shares.lt(0), 'day'].min()
    prior_day = days[list(days).index(first_sale) - 1]
    prior_shares = orders.loc[orders.day.lt(first_sale), 'signed_shares'].sum()
    mark = panel.loc[panel.day.eq(prior_day), 'close'].iloc[0]
    capital = nav.loc[nav.day.eq(prior_day), 'equity'].iloc[0]
    parent_quantity = prior_shares - int(capital / 2 / mark)
    sold = -orders.loc[orders.day.eq(first_sale) & orders.signed_shares.lt(0), 'signed_shares'].sum()
    assert 0 < sold <= parent_quantity


@pytest.mark.parametrize('schedule', [((933, False), (934, True)),
                                      ((932, True), (932, False)), ((932, True), (941, False))])
def test_invalid_phase_order_is_rejected(schedule):
    panel, days = fixture()
    scores = pd.DataFrame({'sh600000': 1.}, index=days)
    with pytest.raises(ValueError, match='execution phases'):
        replay(panel, scores, pd.Series(1., index=days), days[0], days[-1],
               Rule('test', 'score', 1, 1, 0), 10_000, 0, False, execution_schedule=schedule)


def test_quote_uses_its_actual_minute_and_zero_realized_volume_cannot_fill():
    panel, _ = fixture()
    bar = SimpleNamespace(**panel.iloc[0].to_dict())
    bar.open_933 = 20
    assert execution_quote(bar, 10, False, 0, False, 20200102, minute=937) == (10., 100)
    bar.volume_937 = 0
    assert execution_quote(bar, 10, False, 0, False, 20200102, minute=937) is None


def test_minute_risk_does_not_hold_a_late_purchase_before_its_execution_time():
    nav = pd.DataFrame([dict(day=20200102, equity=9995., cash=8995.)])
    orders = pd.DataFrame([dict(day=20200102, code='sh600000', signed_shares=100,
                                price=10., fee=5., minute=937)])
    prices = np.full(len(REGULAR_MINUTES), 10.)
    prices[2] = 11.
    marks = {(20200102, 'sh600000'): prices}
    actual = reprice(nav, orders, set(), marks, 10_000)
    assert actual['minute_max_drawdown'] == pytest.approx(.0005)
    legacy_time = reprice(nav, orders.drop(columns='minute'), set(), marks, 10_000)
    assert legacy_time['minute_max_drawdown'] > .009
