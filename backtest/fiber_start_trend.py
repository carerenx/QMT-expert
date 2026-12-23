"""Offline account selection study. See DayT_v0691_StartTrend.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0691_StartTrend import strong_start

OUT = cost.ROOT/'start_trend'
SOURCE = cost.ROOT/'minute_add/holdout'
FRESH = SOURCE/'peak/fresh'
WINDOWS = ['20200601', '20230103']


def jobs():
    items = [j for j in sample_jobs() if j[0] != 'history']
    for name, folder in [('pool109', SOURCE), ('pool107', FRESH)]:
        codes = pd.read_csv(folder/'audit.csv').query("status=='valid'").code
        items.extend((name, code, folder) for code in codes)
    assert len({j[1] for j in items}) == len(items) == 439
    return items


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        assert end <= len(days) and b['history'].index[start+59] < first
        strong = strong_start(b['history'], first)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        price = b['open'][start, 0]
        matched = round(2141.58 * price / 32.08, 2)
        marks = b['mark'][start:end]+local['div'][start:end].cumsum()[:, None]
        for account, cash in [('fixed', 2141.58), ('matched', matched)]:
            hold = cash+200*np.r_[price, marks.ravel()]
            for slip in (0, 1):
                row = dict(group=group, code=code, start=first, last=days[end-1],
                           account=account, slip=slip, strong=strong, cash=cash,
                           hold=hold[-1]/hold[0]-1, hold_dd=(1-hold/np.maximum.accumulate(hold)).max())
                for name in ['base', 'cap']:
                    r, trades, curve = cost.run(
                        local, cost.PARAMS.assign(reinvest=name == 'base'), start=start, end=end,
                        trace=True, strict_volume=True, slip=slip, cash_start=cash)
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    assert abs(curve[-1]-r.end.iat[0]) < 1e-5
                    assert abs(row['hold']-r.hold.iat[0]) < 1e-9
                    row[name] = r.net.iat[0]
                    row[name+'_dd'] = r.dd.iat[0]
                rows.append(row)
    return rows


def verify(data):
    fixed = data.query("account=='fixed'")
    old = pd.concat(pd.read_csv(path, dtype={'start': str}) for path in
                    [SOURCE/'starts'/f'{c}.csv' for c in fixed.query("group=='pool109'").code.unique()]
                    + [FRESH/'accounts.csv'])
    check = fixed.merge(old, on=['code', 'start', 'slip'], validate='one_to_one')
    assert len(check) == 864
    prior = pd.read_csv(cost.ROOT/'exit_cash/accounts.csv')
    recent = data[data.group.isin(['recent', 'fiber'])].merge(
        prior, on=['group', 'code', 'account', 'slip'], validate='one_to_one')
    assert len(recent) == 892
    for suffix in ['', '_dd']:
        key = 'base'+suffix
        np.testing.assert_allclose(check[key+'_x'], check[key+'_y'], rtol=0, atol=1e-9)
        old_pool = check[check.group=='pool109']
        np.testing.assert_allclose(old_pool['cap'+suffix+'_x'], old_pool['limited'+suffix], rtol=0, atol=1e-9)
        np.testing.assert_allclose(recent[key], recent['all'+suffix], rtol=0, atol=1e-9)
        np.testing.assert_allclose(recent['cap'+suffix], recent['none'+suffix], rtol=0, atol=1e-9)


def compare(data):
    for suffix in ['', '_dd']:
        data['selected'+suffix] = np.where(data.strong, data['base'+suffix], data['cap'+suffix])
        data['passive'+suffix] = np.where(data.strong, data['base'+suffix], data['hold'+suffix])
    data['excess'] = data.base-data.hold
    data['expansion'] = data.base-data.cap
    # Expectation under uniform assignment of the same number of expansion slots.
    share = data.groupby(['account', 'slip', 'group', 'start']).strong.transform('mean')
    data['random_mean'] = data.cap+share*data.expansion
    data['random_dd'] = data.cap_dd+share*(data.base_dd-data.cap_dd)


def rolling(items):
    frames = []
    for group, code, folder in items:
        if group not in ('pool109', 'fiber'):
            continue
        b = load_sample('history' if folder else 'fiber', code, folder)
        frame = pd.read_csv(SOURCE/'starts'/f'{code}.csv', dtype={'start':str, 'end':str})
        assert len(frame) == (110 if group=='fiber' else 64)
        assert frame.code.eq(code).all() and not frame.duplicated(['start', 'slip']).any()
        days = list(b['days'])
        labels = {}
        for first in frame.start.unique():
            assert frame.loc[frame.start==first,'end'].eq(days[days.index(first)+479]).all()
            labels[first] = strong_start(b['history'], first)
        frame['strong'] = frame.start.map(labels)
        frame['group'] = group
        frame['account'] = 'fixed'
        for suffix in ['', '_dd']:
            frame['cap'+suffix] = frame['limited'+suffix]
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    compare(data)
    cols = ['strong', 'base', 'cap', 'selected', 'passive', 'random_mean', 'base_dd', 'selected_dd', 'random_dd']
    data.groupby(['group','slip','start'])[cols].mean().to_csv(OUT/'monthly.csv')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    items = jobs()
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([r for batch in workers.map(sample, items) for r in batch])
    assert len(data) == 2620
    verify(data)
    compare(data)
    rolling(items)
    data.to_csv(OUT/'accounts.csv', index=False)
    keys = ['account', 'slip', 'group', 'start']
    means = data.groupby(keys).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    data.groupby(keys+['strong']).agg(n=('code','size'), excess=('excess','mean'),
        expansion=('expansion','mean'), median=('excess','median')).to_csv(OUT/'groups.csv')
    print((means.loc['fixed', 0]*100).round(2).to_string())
