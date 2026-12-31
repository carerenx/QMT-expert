import json
from types import SimpleNamespace

import pandas as pd
import pytest

from backtest.dayt_single_stock_regime import CAPITAL, DATA, SYMBOL, replay


@pytest.fixture(scope='module')
def snapshot():
    if not (DATA / 'manifest.json').exists():
        pytest.skip('requires frozen QMT research snapshot')
    minute = pd.read_csv(DATA / f'{SYMBOL}_1m_full.csv', dtype={'time': str}).set_index('time')
    raw = pd.read_pickle(DATA / 'candidate_daily_raw.pkl')[SYMBOL]
    adjusted = pd.read_pickle(DATA / 'daily_front.pkl')[SYMBOL]
    factors = pd.read_pickle(DATA / 'candidate_factors.pkl')[SYMBOL]
    return minute, raw, adjusted, factors


@pytest.mark.parametrize(('slip', 'maturity', 'version'), [
    (0, 6, 632), (1, 6, 632), (1, 5.5, 632),
    (0, 6, 633), (1, 6, 633), (5, 6, 633),
    (0, 6, 634), (1, 6, 634), (5, 6, 634),
    (1, 6, 635), (3, 6, 635), (5, 6, 635),
])
def test_frozen_replay_and_ledger(tmp_path, snapshot, slip, maturity, version):
    recovery = version >= 633
    compound = version >= 634
    interim = version == 635
    replay(SimpleNamespace(data=DATA, output=tmp_path, slip_ticks=slip, no_t=False,
                           maturity_multiple=maturity, trim_atr=1, exit_atr=2.5,
                           recovery=recovery, compound=compound, interim=interim))
    minute, raw, adjusted, factors = snapshot
    result = json.loads((tmp_path / 'result.json').read_text())
    orders = pd.read_csv(tmp_path / 'decisions.csv').set_index('order')
    fills = pd.read_csv(tmp_path / 'fills.csv')
    marks = pd.read_csv(tmp_path / 'equity.csv').set_index('time')
    assert result['initial_shares'] == 0 and result['initial_equity'] == CAPITAL
    assert len(marks) == 58080 and marks.index.is_unique
    assert len(fills) == fills.order.nunique()
    labels = {'ENTRY', 'T-SELL', 'T-BUY', 'TRIM', 'EXIT'}
    if recovery:
        labels.update(('RECOVERY-ENTRY', 'RECOVERY-EXIT'))
    if compound:
        labels.update(('BOUNCE-ENTRY', 'BOUNCE-EXIT'))
        if slip == 5:
            labels.remove('TRIM')
    if interim:
        labels.update(('INTERIM-ENTRY', 'INTERIM-EXIT'))
    assert set(fills.label) == labels
    assert set(fills.stock_code) == {SYMBOL}

    cash = CAPITAL
    shares = 0
    fee_total = 0.
    for day, rows in marks.groupby(marks.index.str[:10], sort=False):
        key = day.replace('-', '')
        sellable = shares
        if key in factors.index:
            cash += shares * float(factors.loc[key, 'interest']) * .8
        trades = fills.loc[fills.time.str[:10] == day].set_index('time')
        for trade in trades.itertuples():
            order = orders.loc[trade.order]
            stamp = pd.Timestamp(trade.Index)
            signal_key = stamp.strftime('%Y%m%d%H%M%S')
            following_key = (stamp + pd.Timedelta(minutes=1)).strftime('%Y%m%d%H%M%S')
            following = minute.loc[following_key]
            assert trade.Index == order.time == trade.decision_time
            assert order.price == minute.loc[signal_key, 'close']
            assert 0 < abs(trade.shares) <= abs(order.shares) and trade.shares % 100 == 0
            assert (trade.shares > 0) == (order.shares > 0)
            assert abs(trade.shares) <= minute.loc[signal_key, 'volume'] and following.volume > 0
            previous = float(raw.loc[raw.index < key].close.iloc[-1])
            if key in factors.index:
                previous -= float(factors.loc[key, 'interest'])
            assert abs(following.open / previous - 1) < .095
            side = 1 if trade.shares > 0 else -1
            assert trade.price == round(following.open + side * slip * .01, 2)
            assert side * trade.price <= side * order.limit
            notional = abs(trade.shares) * trade.price
            fee = max(5, notional * .00025) + notional * (.00001 if side > 0 else .00051)
            assert trade.fee == pytest.approx(fee)
            fee_total += fee
            cash -= trade.shares * trade.price + fee
            shares += trade.shares
            sellable += min(0, trade.shares)
            assert sellable >= 0 and cash >= 0 and shares >= 0
            if not compound:
                assert shares <= (300 if recovery else 200)
            assert trade.position == shares and trade.cash == pytest.approx(cash)
            if trade.label == 'TRIM':
                assert trade.shares == -100 and shares == 100
        assert rows.iloc[-1].shares == shares and rows.iloc[-1].cash == pytest.approx(cash)
    assert fee_total == pytest.approx(result['fees']) and shares == result['final_shares'] == 0
    assert cash == pytest.approx(result['final_equity'])
    assert result['net_return'] == pytest.approx(cash / CAPITAL - 1)
    marked = marks.cash + marks.price * marks.shares
    assert (marked - marks.equity).abs().max() < 1e-7
    assert (1 - marked / marked.cummax()).max() == pytest.approx(result['max_drawdown'])

    close = adjusted.close
    tr = pd.concat([adjusted.high - adjusted.low, (adjusted.high - close.shift()).abs(),
                    (adjusted.low - close.shift()).abs()], axis=1).max(axis=1)
    first_buy = fills.iloc[0]
    initial_stamp = pd.Timestamp(first_buy.time)
    initial_day = initial_stamp.strftime('%Y%m%d')
    scale = raw.loc[raw.index < initial_day].close.iloc[-1] / close.loc[close.index < initial_day].iloc[-1]
    entry_threshold = max(raw.loc[raw.index < initial_day].close.iloc[-1],
                          close.loc[close.index < initial_day].tail(20).mean() * scale)
    assert all(minute.loc[stamp.strftime('%Y%m%d%H%M%S'), 'close'] > entry_threshold
               for stamp in (initial_stamp - pd.Timedelta(minutes=1), initial_stamp))
    if maturity == 6:
        eligible = minute.loc[(minute.index.str[8:] != '093000') & (minute.volume > 0)].copy()
        phase = result['transitions'][1]
        assert phase['phase'] == 'mature'
        first_mature = eligible.loc[(eligible.index >= initial_stamp.strftime('%Y%m%d%H%M%S'))
                                    & (eligible.close >= first_buy.price * maturity)].index[0]
        assert first_mature == pd.Timestamp(phase['time']).strftime('%Y%m%d%H%M%S')
        window = eligible.loc[first_mature:'20260629103400']
        prior_atr = (tr.rolling(14).mean() * raw.close / close).shift()
        atr = window.index.str[:8].map(prior_atr)
        peak = window.close.cummax()
        exits = [('EXIT', 2.5)] if 'TRIM' not in labels else [('TRIM', 1), ('EXIT', 2.5)]
        for label, multiplier in exits:
            first_breach = window.loc[window.close <= (peak - multiplier * atr).cummax()].index[0]
            trade = fills.loc[fills.label == label].iloc[0]
            assert first_breach == pd.Timestamp(trade.time).strftime('%Y%m%d%H%M%S')
        assert result['net_return'] > 5
    else:
        assert (fills.label == 'ENTRY').sum() == 2
        reentry = fills.loc[fills.label == 'ENTRY'].iloc[1]
        order = orders.loc[reentry.order]
        assert order.strong and order.price > order.high60 and reentry.shares == 100

    if recovery:
        buy, sell = fills.loc[fills.label.str.startswith('RECOVERY-')].itertuples()
        entry_stamp = pd.Timestamp(buy.time)
        entry_key = entry_stamp.strftime('%Y%m%d%H%M%S')
        sell_key = pd.Timestamp(sell.time).strftime('%Y%m%d%H%M%S')
        old_exit = pd.Timestamp(fills.loc[fills.label == 'EXIT', 'time'].iloc[0]).strftime('%Y%m%d%H%M%S')
        anchor = eligible.loc[initial_stamp.strftime('%Y%m%d%H%M%S'):old_exit].close.max()
        trough = eligible.loc[old_exit:entry_key].close.min()
        assert anchor == pytest.approx(599.85) and trough <= anchor * .5
        previous = raw.close.shift()
        dividend = factors.interest.reindex(raw.index, fill_value=0)
        scale_by_day = (previous - dividend) / close.shift()
        prior_three = close.rolling(3).max().shift() * scale_by_day
        cleared = eligible.loc[old_exit:entry_key].copy()
        crossed = (cleared.close > cleared.index.str[:8].map(prior_three)) & (cleared.close.cummin() <= anchor * .5)
        minute_times = pd.to_datetime(cleared.index, format='%Y%m%d%H%M%S').to_series(index=cleared.index)
        confirmed = crossed & crossed.shift(fill_value=False) & minute_times.diff().eq(pd.Timedelta(minutes=1))
        assert confirmed[confirmed].index[0] == entry_key
        assert buy.shares == -sell.shares
        if not compound:
            assert buy.shares == 300
        usable = fills.iloc[buy.Index - 1].cash
        limit = orders.loc[buy.order, 'limit']
        buy_value = buy.shares * limit
        assert buy_value + max(5, buy_value * .00025) + buy_value * .00001 <= usable
        assert usable < (buy.shares + 100) * limit

        # Convert prices to the same reference by undoing dividends after the recovery entry.
        held = eligible.loc[entry_key:sell_key].iloc[1:]
        dividend_addback = dividend.loc[entry_key[:8]:sell_key[:8]].cumsum()
        held_prices = held.close + held.index.str[:8].map(dividend_addback)
        peak = held_prices.cummax().clip(lower=buy.price)
        atr_by_day = tr.rolling(14).mean().shift() * scale_by_day
        atr = held.index.str[:8].map(atr_by_day)
        tightened = peak >= trough + .60 * (anchor - trough)
        trail = (peak - atr * tightened.map({True: 1.5, False: 4})).cummax()
        assert held_prices[held_prices <= trail].index[0] == sell_key
        if not compound:
            assert result['dividends'] == pytest.approx(70.8)
            assert result['net_return'] > 8

    rebound_periods = []
    if interim:
        rebound_periods.append(('INTERIM', '1000', '1430', .35, .35, .75, old_exit, entry_key))
    if compound:
        rebound_periods.append(('BOUNCE', '1300', '1445', .30, 1, .35, sell_key, '99999999999999'))
    for prefix, start, end, shock, target, stop, phase_start, phase_end in rebound_periods:
        rebound_entry = None
        for trade in fills.loc[fills.label.str.startswith(prefix + '-')].itertuples():
            order = orders.loc[trade.order]
            date = pd.Timestamp(order.time)
            key = date.strftime('%Y%m%d%H%M%S')
            assert phase_start < key < phase_end
            if trade.label == prefix + '-ENTRY':
                assert rebound_entry is None and start <= date.strftime('%H%M') <= end
                today = eligible.loc[key[:8] + '093100':key].close
                assert today.iloc[0] - today.min() >= shock * order.atr
                assert order.price - today.min() >= .35 * order.atr
                rebound_entry = trade
            else:
                assert rebound_entry and trade.time[:10] > rebound_entry.time[:10]
                if trade.position - trade.shares == rebound_entry.position:
                    change = order.price - rebound_entry.price + dividend.loc[
                        pd.Timestamp(rebound_entry.time).strftime('%Y%m%d'):key[:8]].iloc[1:].sum()
                    assert change >= target * order.atr or change <= -stop * order.atr
                if not trade.position:
                    rebound_entry = None
        assert rebound_entry is None
    if interim:
        assert (fills.label == 'INTERIM-ENTRY').sum() == 7
        if slip <= 3:
            assert buy.shares == 500 and result['net_return'] > 15
        else:
            assert buy.shares < 500 and result['net_return'] < 15
    elif compound:
        if slip <= 1:
            assert buy.shares == 400 and (fills.label == 'BOUNCE-ENTRY').sum() == 7
            assert result['net_return'] > 12
        else:
            assert buy.shares < 400 and result['net_return'] < 12
