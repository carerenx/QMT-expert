"""Offline lot attribution and paired replay. See DayT_v0692_LotTrend.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0692_LotTrend import LotTrend

OUT = cost.ROOT/'lot_trend'


def components(before, after, limit):
    # Attribute only filled shares above the original 200.
    extra = max(0, after-200)-max(0, before-200)
    later = max(0, after-limit)-max(0, before-limit)
    return extra-later, later


def proceeds(b, trades, start, end, profit):
    """Net proceeds per purchased share. Allocate each partial sale pro rata."""
    days = b['days'][start:end]
    dividends = dict(zip(days, b['div'][start:end].cumsum()))
    value = b['close'][end-1, -1]+dividends[days[-1]]
    remaining = 1.
    net = {}
    total = 0.
    for t in trades.iloc[::-1].itertuples():
        if t.quantity < 0:
            fraction = -t.quantity/(t.shares-t.quantity)
            sale = t.price+t.fee/t.quantity+dividends[t.day]
            value = fraction*sale+(1-fraction)*value
            remaining *= 1-fraction
        else:
            change = value-dividends[t.day]-t.price-t.fee/t.quantity
            net[t.day] = (change, remaining)
            total += change*t.quantity
    total += 200*(value-b['open'][start, 0])
    assert abs(total-profit) < 1e-5
    return net


def events(b, trades, quotas, strong, end, key, net):
    indices = {day:i for i, day in enumerate(b['days'])}
    for t in trades[trades.quantity > 0].itertuples():
        i = indices[t.day]
        source, limit = quotas[i]
        original, later = components(t.shares-t.quantity, t.shares, limit)
        change, remaining = net[t.day]
        for label, qty in [(source, original), ('later', later)]:
            if qty == 0:
                continue
            row = dict(**key, day=t.day, source=label, qty=qty, strong=strong[i], price=t.price,
                       pnl=qty*change, open_fraction=remaining, net_return=change/t.price)
            # Hypothetical holding after the fill, independent of later strategy sales.
            for horizon in (20, 60):
                j = i+horizon
                if j < end:
                    mark = b['close'][j, -1]+b['div'][i+1:j+1].sum()
                    row[f'ret{horizon}'] = mark/t.price-1
            yield row


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    h = b['history']
    slow = h.rolling(60).mean()
    strong = ((h > slow) & (h.rolling(20).mean() > slow)).to_numpy()[59:]
    assert (h.index[59:] < np.asarray(days)).all()
    rows = []
    fills = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        matched = round(2141.58*b['open'][start, 0]/32.08, 2)
        for account, cash in [('fixed', 2141.58), ('matched', matched)]:
            for slip in (0, 1):
                key = dict(group=group, code=code, start=first, account=account, slip=slip)
                row = dict(**key, initial_strong=strong[start])
                for mode in ['base', 'selective', 'all', 'locked', 'reverse']:
                    policy = LotTrend(mode, strong)
                    result, trades, curve = cost.run(
                        local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                        guard=policy, timing=policy, slip=slip, cash_start=cash)
                    r = result.iloc[0]
                    assert abs(curve[-1]-r.end) < 1e-5
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    row[mode] = r.net
                    row[mode+'_dd'] = r.dd
                    if mode == 'base' and slip == 0:
                        net = proceeds(local, trades, start, end, curve[-1]-curve[0])
                        fills.extend(events(local, trades, policy.quotas, strong, end, key, net))
                    if group == 'fiber' and account == 'fixed' and slip == 0:
                        trades.to_csv(OUT/f'{mode}.csv', index=False)
                rows.append(row)
    return rows, fills


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(cost.ROOT/'start_trend'/'accounts.csv', dtype={'start':str})
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, jobs()))
    data = pd.DataFrame([row for rows, _ in batches for row in rows])
    fills = pd.DataFrame([f for _, batch in batches for f in batch])
    keys = ['group', 'code', 'start', 'account', 'slip']
    check = data.merge(prior, on=keys, validate='one_to_one')
    assert len(check) == len(data) == len(prior) == 2620
    assert check.initial_strong.eq(check.strong).all()
    for col in ['base', 'base_dd']:
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data.to_csv(OUT/'accounts.csv', index=False)
    fills.to_csv(OUT/'fills.csv', index=False)
    means = data.groupby(['account', 'slip', 'group', 'start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc['fixed', 0]).round(2).to_string())
