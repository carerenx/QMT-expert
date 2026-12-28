"""Offline validation only. See DayT_v0710_Holdout.md for commands and frozen criteria."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import random
import re
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd

from backtest import fiber_history as history
from backtest.fiber_start_trend import cost, jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0709_PeakFilter import PeakFilter

OUT = history.ROOT / 'holdout710'
MANIFEST = Path(__file__).resolve().parents[1] / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0710_Holdout.txt'
STARTS = ('20200601', '20230103')


def select():
    pool = {p.name[2:8]+'.'+p.name[:2].upper() for p in (history.LOCAL/'2020_1min').glob('*_2020.txt')
            if p.name.startswith(('sh60','sz00'))}
    used = {code for _, code, _ in jobs()}
    for p in history.ROOT.rglob('*.csv'):
        if OUT in p.parents or p == history.ROOT/'transfer/pool.csv':
            continue
        used.update(re.findall(r'\b[0-9]{6}\.(?:SH|SZ)\b', p.read_bytes().decode('ascii', 'ignore')))
    sample = random.Random(710).sample(sorted(pool-used), 600)
    print(len(pool), len(used & pool), len(pool-used), len(sample))
    with MANIFEST.open('x', encoding='ascii', newline='\n') as f:
        f.writelines(code+'\n' for code in sample)


@lru_cache(maxsize=1)
def sources():
    z = ZipFile(history.LOCAL.parents[1]/'股票日线/股票全量数据.zip')
    files = {x.split('/')[-1][:-4]:x for x in z.namelist() if x.endswith('.csv')}
    return z, files, history.calendar()


def audit(code):
    z, files, dates = sources()
    if code not in files:
        return 'no daily'
    try:
        raw = pd.read_csv(z.open(files[code]), dtype={'交易日':str}).set_index('交易日').sort_index()
        b = history.prepare(code, raw, dates)
        assert len(b['days']) == 1152 and b['history'].index.min() >= '20200101'
        assert np.array_equal(b['history'].index[60:], b['days'][:-1])
        if not all(np.isfinite(b[k]).all() for k in ('history','previous','open','close','mark','volume','div')):
            return 'nonfinite'
        pd.to_pickle(b, OUT/(code+'.pkl'))
        return 'valid'
    except (ValueError, FileNotFoundError) as exc:
        return str(exc)


def collect():
    OUT.mkdir(exist_ok=True)
    codes = MANIFEST.read_text().splitlines()
    assert len(set(codes)) == len(codes) == 600
    assert set(codes).isdisjoint(code for _, code, _ in jobs())
    with ProcessPoolExecutor(max_workers=6) as workers:
        records = pd.DataFrame({'code':codes, 'status':list(workers.map(audit, codes))})
    records.to_csv(OUT/'audit.csv', index=False)
    print(records.status.value_counts())


def trend(history):
    ma = history.rolling(20).mean()
    return (ma < ma.shift(3)).to_numpy()[59:]


def replay(code):
    b = pd.read_pickle(OUT/(code+'.pkl'))
    days = list(b['days'])
    allow = trend(b['history'])
    rows = []
    for first, last in zip(STARTS, ('20220524', '20241225')):
        start = days.index(first)
        end = start + 480
        assert days[end-1] == last and (b['history'].index[59:] < b['days']).all()
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            row = dict(code=code, start=first, slip=slip)
            policy = PeakFilter(allow)
            for name, rule in [('base', None), ('candidate', policy)]:
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=rule, timing=rule)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < 1e-5
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
            row['plans'] = sum(bool(allow[i]) for i in policy.decisions)
            if not row['plans']:
                assert row['base'] == row['candidate'] and row['base_dd'] == row['candidate_dd']
            rows.append(row)
    return rows


def assess(data):
    groups = data.groupby(['start','slip'])[['base','candidate','base_dd','candidate_dd']].mean()
    assert len(groups) == 4
    diff = data.candidate - data.base
    paired = data.assign(diff=diff).query('slip == 1').pivot(index='code', columns='start', values='diff')
    assert paired.shape == (data.code.nunique(), 2) and not paired.isna().any().any()
    stock = paired.mean(axis=1)
    rng = np.random.default_rng(710)
    means = rng.choice(stock.to_numpy(), size=(10000, len(stock))).mean(axis=1)
    low, high = np.quantile(means, [.025, .975])
    trimmed = stock.sort_values().iloc[:-3].mean()
    passed = (groups.candidate > groups.base).all() and (groups.candidate_dd <= groups.base_dd).all()
    return groups, dict(mean=stock.mean(), low=low, high=high, trimmed=trimmed,
                        passed=bool(passed and low > 0 and trimmed > 0))


def study():
    records = pd.read_csv(OUT/'audit.csv')
    assert records.code.tolist() == MANIFEST.read_text().splitlines()
    codes = records.loc[records.status == 'valid', 'code']
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([row for batch in workers.map(replay, codes) for row in batch])
    assert len(data) == 4*len(codes) and not data.duplicated(['code','start','slip']).any()
    groups, stats = assess(data)
    data.to_csv(OUT/'accounts.csv', index=False)
    print((groups*100).round(5).to_string())
    print(stats)


if __name__ == '__main__':
    {'select':select, 'collect':collect, 'study':study}[sys.argv[1]]()
