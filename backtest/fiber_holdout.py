"""Frozen v0668 cap replay. See DayT_v0668_AddMinute.md."""
import random
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd

from backtest import fiber_history as history
from backtest.fiber_minute import OUT as MINUTE, replay

OUT = MINUTE/'holdout'


def collect(folder_out=OUT,seed=668,exclude=()):
    dates = history.calendar()
    used = {'601869.SH'}
    used.update(exclude)
    for folder in ['history','transfer','staged','reentry','guard','guard/repeat','regime','buyback']:
        used.update(pd.read_csv(history.ROOT/folder/'sample.csv').code)
    for group in ['develop','validate','high','fiber']:
        used.update(pd.read_csv(MINUTE/(group+'.csv')).code)
    pool = {p.name[2:8]+'.'+p.name[:2].upper() for p in (history.LOCAL/'2020_1min').glob('*_2020.txt')
            if p.name.startswith(('sh60','sz00'))}
    sample = random.Random(seed).sample(sorted(pool-used),240)
    assert used.isdisjoint(sample)
    print('pool, excluded, sample',len(pool),len(pool & used),len(sample),flush=True)
    manifest = folder_out/'codes.csv'
    if manifest.exists():
        assert sample==pd.read_csv(manifest).code.tolist()
    else:
        pd.Series(sample,name='code').to_csv(manifest,index=False)
    rows = []
    with ZipFile(history.LOCAL.parents[1]/'股票日线/股票全量数据.zip') as z:
        files = {x.split('/')[-1][:-4]:x for x in z.namelist() if x.endswith('.csv')}
        for code in sample:
            try:
                if code not in files:
                    raise ValueError('no daily')
                raw = pd.read_csv(z.open(files[code]),dtype={'交易日':str}).set_index('交易日').sort_index()
                bars = history.prepare(code,raw,dates)
                assert len(bars['days'])==1152 and bars['days'][0]=='20200403' and bars['days'][-1]=='20241231'
                pd.to_pickle(bars,folder_out/(code+'.pkl'))
                reason = 'valid'
            except (ValueError,FileNotFoundError) as exc:
                reason = str(exc)
            rows.append(dict(code=code,status=reason))
    audit = pd.DataFrame(rows)
    audit.to_csv(folder_out/'audit.csv',index=False)
    print(audit.status.value_counts(),flush=True)


def study():
    audit = pd.read_csv(OUT/'audit.csv')
    assert audit.code.tolist()==pd.read_csv(OUT/'codes.csv').code.tolist()
    rows = []
    legs = []
    for code in audit.query("status=='valid'").code:
        bars = pd.read_pickle(OUT/(code+'.pkl'))
        for slip in [0,1]:
            for rule in ['base','cap']:
                result,adds,offsets = replay(bars,slip,rule)
                rows.append(dict(code=code,slip=slip,rule=rule,**result))
                if rule=='base':
                    original = adds
            for day in sorted(original.keys()|offsets.keys()):
                old = original.get(day)
                new = adds.get(day)
                legs.append(dict(code=code,day=day,slip=slip,minute=offsets.get(day),
                                 old_qty=old.quantity if old else 0,new_qty=new.quantity if new else 0,
                                 old_price=old.price if old else None,new_price=new.price if new else None))
    data = pd.DataFrame(rows)
    data.to_csv(OUT/'accounts.csv',index=False)
    pd.DataFrame(legs).to_csv(OUT/'legs.csv',index=False)
    print(data.groupby(['slip','rule'])[['net','dd','fills','fees','hold']].mean())


def report():
    data = pd.read_csv(OUT/'accounts.csv')
    legs = pd.read_csv(OUT/'legs.csv')
    valid = pd.read_csv(OUT/'audit.csv').query("status=='valid'")
    assert len(data)==4*len(valid) and set(data.code)==set(valid.code)
    assert not data.duplicated(['code','slip','rule']).any()
    before = data.end/(1+data.net)
    for year in history.YEARS:
        equity = data[str(year)]
        data[str(year)] = equity/before-1
        before = equity
    summary = data.groupby(['slip','rule'])[['net','dd']+list(map(str,history.YEARS))].mean()
    summary.to_csv(OUT/'summary.csv')
    print(summary.to_string())
    for slip,group in data.groupby('slip'):
        net = group.pivot(index='code',columns='rule',values='net')
        diff = net.cap-net.base
        rng = np.random.default_rng(668)
        means = rng.choice(diff.to_numpy(),size=(10000,len(diff))).mean(axis=1)
        print(slip,'mean, interval, median',diff.mean(),np.quantile(means,[.025,.975]),diff.median())
        print('wins losses ties',sum(diff>1e-9),sum(diff< -1e-9),sum(abs(diff)<=1e-9))
        print('extremes',diff.idxmin(),diff.min(),diff.idxmax(),diff.max())
        print('drop top / bottom five',diff.sort_values().iloc[:-5].mean(),diff.sort_values().iloc[5:].mean())
        events = legs[legs.slip==slip]
        old = events[events.old_qty>0]
        print('base, matched, no signal, new only, average improvement',
              len(old),old.new_price.count(),old.minute.isna().sum(),
              sum((events.old_qty==0)&(events.new_qty>0)),(1-old.new_price/old.old_price).mean())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'collect':collect,'study':study,'report':report}[sys.argv[1]]()
