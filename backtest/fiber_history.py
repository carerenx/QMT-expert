"""Offline local replay. See DayT_v0658_Intraday.md."""
import random
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd

from backtest.fiber_transfer import LOCAL, TIMES, FIELDS, path_for
from backtest.fiber_cycle import ROOT, CASH, KEYS, strategy, run

OUT = ROOT/'history'
YEARS = range(2020,2025)


def calendar():
    parts = []
    for year in YEARS:
        with ZipFile(LOCAL.parent/'1分钟_指数_按年汇总'/f'{year}_1min.zip') as z:
            with z.open(f'000001_{year}.txt') as f:
                index = pd.read_csv(f, usecols=[1,2], dtype=str)
                parts.extend(index.iloc[index.iloc[:,1].eq('1500').values,0])
    assert len(parts)==1212 and parts==sorted(set(parts))
    return pd.Index(parts)


def prepare(code, raw, dates, repair=None):
    raw = raw.loc['20200102':'20241231']
    if not raw.index.equals(dates):
        raise ValueError('daily gap')
    if (raw['涨跌幅（%）'].abs()>10.6).any():
        raise ValueError('price limit anomaly')
    diff = (raw['收盘价'].shift()-raw['前收盘价']).fillna(0.)
    if ((diff<-.001) | (diff/raw['前收盘价']>.075)).any():
        raise ValueError('large or negative adjustment')
    if ((raw['总股本（万股）'].pct_change().abs()>.01) & (diff>.001)).any():
        raise ValueError('capital action')
    chunks = []
    for year in YEARS:
        part = pd.read_csv(path_for(code,year),header=0,names=['ticker','day','minute']+FIELDS,
                           dtype={'day':str,'minute':str})
        chunks.append(part)
    frame = pd.concat(chunks,ignore_index=True)
    if repair is not None:
        repair(frame)
    frame = frame[frame.minute!='0930']
    if not (len(frame)==240*len(dates) and np.array_equal(frame.day.values,np.repeat(dates.values,240))
            and np.array_equal(frame.minute.values,np.tile([x[:4] for x in TIMES],len(dates)))):
        raise ValueError('minute gap')
    if not (frame.low.gt(0)&frame.open.between(frame.low,frame.high)&frame.close.between(frame.low,frame.high)&frame.volume.ge(0)).all():
        raise ValueError('invalid OHLCV')
    values = {k:frame[k].to_numpy().reshape(-1,240) for k in ['open','close','volume']}
    if not np.allclose(values['close'][:,-1],raw['收盘价'],atol=.001):
        raise ValueError('close mismatch')
    if (values['volume'].sum(axis=1)<=0).any():
        raise ValueError('zero volume')
    mark = frame.close.where(frame.volume.gt(0)).ffill().to_numpy().reshape(-1,240)
    if not np.isfinite(mark).all() or not np.allclose(mark[:,-1],values['close'][:,-1]):
        raise ValueError('invalid mark')
    adjusted = (raw['收盘价']/raw['前收盘价']).cumprod()
    b = {k:v[60:] for k,v in values.items()}
    b.update(days=dates[60:].values,history=adjusted.iloc[:-1],div=diff.values[60:]*.8,
             previous=raw['前收盘价'].values[60:],mark=mark[60:])
    return b


def collect():
    OUT.mkdir(exist_ok=True,parents=True)
    dates = calendar()
    pool = sorted(p.name[2:8]+'.'+p.name[:2].upper() for p in (LOCAL/'2020_1min').glob('*_2020.txt')
                  if p.name.startswith(('sh60','sz00')) and not p.name.startswith('sh601869'))
    sample = random.Random(658).sample(pool,120)
    pd.Series(sample,name='code').to_csv(OUT/'sample.csv',index=False)
    rows = []
    with ZipFile(LOCAL.parents[1]/'股票日线/股票全量数据.zip') as z:
        files = {x.split('/')[-1][:-4]:x for x in z.namelist() if x.endswith('.csv')}
        for code in sample:
            try:
                if code not in files:
                    raise ValueError('no daily')
                raw = pd.read_csv(z.open(files[code]),dtype={'交易日':str}).set_index('交易日').sort_index()
                b = prepare(code,raw,dates)
                pd.to_pickle(b,OUT/(code+'.pkl'))
                reason = 'valid'
            except (ValueError,FileNotFoundError) as e:
                reason = str(e)
            rows.append(dict(code=code,status=reason))
    audit = pd.DataFrame(rows)
    audit.to_csv(OUT/'audit.csv',index=False)
    print(len(pool),dates[60],dates[-1],audit.status.value_counts())


def replay():
    from Stragety.MiniQMT_Stragety.DayT.DayT_v0658_Intraday import session
    audit = pd.read_csv(OUT/'audit.csv')
    params = pd.DataFrame([strategy.PARAMETERS],columns=KEYS)
    rows = []
    legs = []
    for code in audit[audit.status=='valid'].code:
        b = pd.read_pickle(OUT/(code+'.pkl'))
        initial = CASH + 200*b['open'][0,0]
        for rule in ['hold','cycle','dayt','cycle_slip','dayt_slip','dayt_reserve']:
            def overlay(bars,i,cash,slip,settled):
                orders = session(bars,i,cash,slip)
                if rule=='dayt_reserve' and orders and orders[0][1]<0:
                    proceeds = cash + 100*orders[0][2] - orders[0][3]
                    if proceeds < 110*bars['previous'][i]*1.00026 + 6:
                        return []
                for minute,size,price,fee in orders:
                    legs.append([code,rule,bars['days'][i],TIMES[minute],size,price,fee,len(orders)])
                return orders
            p = params.assign(rise=100.) if rule=='hold' else params
            row, trades, curve = run(b,p,trace=True,strict_volume=True,slip=int(rule.endswith('slip')),
                                     intraday=overlay if rule.startswith('dayt') else None)
            assert abs(curve[-1]-row.end.iat[0])<1e-5
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            data = row.iloc[0].to_dict()
            last = initial
            for year in YEARS:
                key = str(year)
                equity = data[key]
                data[key] = equity/last-1
                last = equity
            data['early'] = row['2022'].iat[0]/initial-1
            data['late'] = last/row['2022'].iat[0]-1
            rows.append(dict(code=code,rule=rule,**data))
    f = pd.DataFrame(rows)
    f.to_csv(OUT/'results.csv',index=False)
    pd.DataFrame(legs,columns=['code','rule','day','time','qty','price','fee','legs']).to_csv(OUT/'orders.csv',index=False)
    print(f.groupby('rule').mean(numeric_only=True).round(5).to_string())


if __name__ == '__main__':
    {'collect':collect,'replay':replay}[sys.argv[1]]()
