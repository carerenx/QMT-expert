"""Offline replay. See DayT_v0661_SellFilter.md."""
from functools import cache
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd
from backtest import fiber_buyback as buyback
from backtest import fiber_cost as cost
from backtest import fiber_transfer as source
from Stragety.MiniQMT_Stragety.DayT import DayT_v0661_SellFilter as model
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee

OUT = cost.ROOT/'sell'


@cache
def market():
    chunks = []
    for year in range(2020,2026):
        path = source.LOCAL.parent/'1分钟_指数_按年汇总'/f'{year}_1min.zip'
        with ZipFile(path) as archive:
            with archive.open(f'000001_{year}.txt') as src:
                f = pd.read_csv(src,header=0,names=['code','day','minute']+source.FIELDS,
                                dtype={'day':str,'minute':str})
        f.index = f.day+f.minute+'00'
        chunks.append(f.loc[f.day<'20251218',['open','close']])
    chunks.append(pd.read_csv(OUT/'index.csv',dtype={'time':str}).set_index('time'))
    f = pd.concat(chunks)
    f = f[f.index.str[8:]!='093000']
    days = cost.history.calendar().append(pd.read_csv(cost.recent.guard.OUT/'dates.csv',
                     header=None,dtype=str)[0].tail(473).pipe(pd.Index))
    expected = pd.Index([d+t for d in days for t in source.TIMES])
    missing = ['20200722'+t for t in source.TIMES[:4]]
    assert f.index.equals(expected.drop(missing))
    assert f.gt(0).all().all()
    f = f.reindex(expected)
    closes = f.close.to_numpy().reshape(-1,240)
    daily = pd.read_csv(cost.recent.guard.OUT/'index.csv',dtype={'day':str}).set_index('day').close
    assert (pd.Series(closes[:,-1],index=days).loc[daily.index]-daily).abs().lt(.011).all()
    return pd.DataFrame(closes/f.open.to_numpy().reshape(-1,240)[:,0:1]-1,index=days)


def attach(b):
    b['market'] = market().loc[b['days']].to_numpy()


def signals(dev):
    mode = 'develop' if dev else 'validate'
    trades = pd.read_csv(cost.OUT/(mode+'_orders.csv'),dtype={'day':str,'time':str})
    trades = trades.query("rule=='4pct_200' and slip==0").drop_duplicates(['code','day'])
    trades = trades[trades.qty<0]
    rows = []
    for code,b in (cost.old_samples() if dev else cost.new_samples()):
        attach(b)
        for t in trades[trades.code==code].itertuples():
            i = np.searchsorted(b['days'],t.day)
            fill = source.TIMES.index(t.time)
            assert b['days'][i]==t.day and abs(b['open'][i,fill]-t.price)<.001
            row = dict(code=code,day=t.day,**model.flags(b,i,fill-1))
            for n in [5,15,30,60]:
                if fill+n<=240:
                    price = b['mark'][i,fill+n-1]
                    row['gross'+str(n)] = (t.price-price)/t.price
                    row[str(n)] = (t.price-price-(t.fee+fee(price,200))/200)/t.price
            rows.append(row)
    events = pd.DataFrame(rows)
    events.to_csv(OUT/(mode+'_events.csv'),index=False)
    summary = []
    for rule in ['base',*model.RULES]:
        sample = events if rule=='base' else events[events[rule]]
        stats = dict(rule=rule,stocks=sample.code.nunique())
        for n in ['5','15','30','60']:
            values = sample[n].dropna()
            stats['n'+n] = len(values)
            stats['r'+n] = values.mean()
            stats['gross'+n] = sample['gross'+n].mean()
            stats['win'+n] = (values>0).mean()
        summary.append(stats)
    f = pd.DataFrame(summary).set_index('rule')
    f.to_csv(OUT/(mode+'_signals.csv'))
    print(f.round(5).to_string())
    if dev:
        choice = f.drop('base').query('n30>=30').r30.idxmax()
        (OUT/'selected.txt').write_text(choice)
        print('locked',choice)


if __name__=='__main__':
    if sys.argv[1]=='signals':
        signals(True)
        signals(False)
    elif sys.argv[1]=='replay':
        cost.fiber_check(OUT,model,attach)
        cost.study(True,OUT,model,locked=True,prepare=attach)
        cost.study(False,OUT,model,high=buyback.high_samples(),prepare=attach)
        cost.study(False,OUT,model,prepare=attach)
