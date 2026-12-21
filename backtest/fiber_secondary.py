"""Offline second stock study. See DayT_v0675_Secondary.md."""
from concurrent.futures import ProcessPoolExecutor
import sys
from zipfile import ZipFile
import numpy as np
import pandas as pd
from backtest import fiber_history as history
from backtest.fiber_limits import codes, cost, SOURCE, starts, LENGTH
from backtest.fiber_flat import OUT as PRIOR
from backtest.fiber_flat import gaps as gap_records
from Stragety.MiniQMT_Stragety.DayT.DayT_v0675_Secondary import Secondary

OUT = SOURCE/'secondary'
BANK = '601988.SH'


def repair(frame):
    path = history.LOCAL.parents[1]/'A股分钟数据/1m_price_zip/2023/20230906.parquet'
    part = pd.read_parquet(path,filters=[('code','=',BANK)])
    last = part.iloc[-1]
    mask = (frame.day=='20230906') & (frame.minute=='1500')
    assert mask.sum()==1 and frame.loc[mask,'volume'].iat[0]==0
    assert str(last.trade_time)=='2023-09-06 15:00:00' and last.close==3.71 and last.vol==1426200
    for field in ['open','high','low','close']:
        frame.loc[mask,field] = last[field]
    frame.loc[mask,'volume'] = int(last.vol/100)


def collect():
    with ZipFile(history.LOCAL.parents[1]/'股票日线/股票全量数据.zip') as z:
        path = next(x for x in z.namelist() if x.endswith(BANK+'.csv'))
        raw = pd.read_csv(z.open(path),dtype={'交易日':str}).set_index('交易日').sort_index()
    old = history.prepare(BANK,raw,history.calendar(),repair)
    folder = cost.recent.source.OUT
    dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
    parts = pd.read_pickle(folder/(BANK+'.pkl'))
    new = cost.recent.source.prepare(BANK,*parts[1:],dates,cost.recent.source.CUT)[0]
    for b in [old,new]:
        adjusted = b['history']
        vol = adjusted.pct_change().rolling(20).std()
        b['eligible'] = ((vol<=.02)&(adjusted>=adjusted.rolling(20).mean())).to_numpy()[59:]
        assert len(b['eligible'])==len(b['days']) and adjusted.index.min()>='20200101'
        print(b['days'][0],b['days'][-1],len(b['days']),b['eligible'].sum(),b['div'].sum())
    bank = {k:np.concatenate([old[k],new[k]]) for k in ['days','eligible','div','open','volume','mark','previous']}
    fiber = cost.load(add_new=True)
    assert np.array_equal(bank['days'],fiber['days'])
    assert all(np.isfinite(bank[k]).all() for k in ['open','mark','volume','div','previous'])
    pd.to_pickle(bank,OUT/'bank.pkl')


def align(b):
    bank = pd.read_pickle(OUT/'bank.pkl')
    indices = pd.Index(bank['days']).get_indexer(b['days'])
    assert indices[0]>=0 and np.all(np.diff(indices)==1)
    return {k:v[indices[0]:indices[-1]+1] for k,v in bank.items()}


def evaluate(code,b,group,indices,length):
    bank = align(b)
    if group=='fresh':
        old = pd.read_csv(SOURCE/'peak'/'fresh'/'accounts.csv',dtype={'start':str})
        prices = b['history']
        armed = (prices>=1.8*prices.rolling(80).min()).to_numpy()[59:]
    else:
        old = pd.read_csv(PRIOR/(group+'.csv'),dtype={'start':str})
        gaps = pd.read_csv(PRIOR/(group+'_gaps.csv'),dtype={'start':str,'last':str})
        gaps = gaps[gaps.code==code]
    baseline = old[old.code==code].set_index(['start','slip'])
    rows = []
    for start in indices:
        day = b['days'][start]
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        for slip in [0,1]:
            base = baseline.loc[(day,slip)]
            if group=='fresh' and not armed[start:start+length].any():
                events = []
                dates = set()
            elif group=='fresh':
                result,orders,_ = cost.run(local,cost.PARAMS,start=start,end=start+length,slip=slip,
                                           trace=True,strict_volume=True)
                assert abs(result.net.iat[0]-base.base)<1e-9
                events = list(gap_records(local,orders,start+length))
                dates = {r['last'] for r in events if r['closed']}
            else:
                events = gaps[(gaps.start==day)&(gaps.slip==slip)]
                dates = set(events[events.closed]['last'])
            for fraction in [.5,1.]:
                policy = Secondary(bank,fraction)
                net = base.base
                dd = base.base_dd
                missed = 0
                if len(events):
                    result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=start+length,slip=slip,
                                                   trace=True,strict_volume=True,secondary=policy)
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    assert abs(result.end.iat[0]-curve[-1])<1e-5
                    net = result.net.iat[0]
                    dd = result.dd.iat[0]
                    missed = len(dates-set(trades[trades.quantity>0].day))
                rows.append(dict(code=code,start=day,slip=slip,fraction=fraction,base=base.base,
                                 base_dd=base.base_dd,net=net,dd=dd,orders=len(policy.orders),
                                 blocked=policy.blocked,missed=missed,rebuys=len(dates),held=policy.shares))
    return pd.DataFrame(rows)


def replay(code):
    b = pd.read_pickle(SOURCE/(code+'.pkl'))
    return evaluate(code,b,'sample',starts(b['days']),LENGTH)


def replay_fresh(code):
    b = pd.read_pickle(SOURCE/'peak'/'fresh'/(code+'.pkl'))
    return evaluate(code,b,'fresh',starts(b['days']),LENGTH)


def fresh():
    folder = SOURCE/'peak'/'fresh'
    audit = pd.read_csv(folder/'audit.csv')
    pool = audit.query("status=='valid'").code.tolist()
    assert len(pool)==107 and BANK not in pool and set(pool).isdisjoint(codes())
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.concat(workers.map(replay_fresh,pool),ignore_index=True)
    prior = pd.read_csv(folder/'accounts.csv',dtype={'start':str})
    check = data.merge(prior,on=['code','slip','start'],validate='many_to_one')
    assert len(check)==len(data)==107*32*4 and (check.base_x-check.base_y).abs().max()<1e-9
    data.to_csv(OUT/'fresh.csv',index=False)


def study():
    pool = codes()[1:]
    assert BANK not in pool
    with ProcessPoolExecutor(max_workers=8) as workers:
        pd.concat(workers.map(replay,pool),ignore_index=True).to_csv(OUT/'sample.csv',index=False)
    b = cost.load(add_new=True)
    evaluate('601869.SH',b,'fiber',starts(b['days']),LENGTH).to_csv(OUT/'fiber.csv',index=False)
    rows = []
    for slip in [0,1]:
        for fraction in [0.,.5,1.]:
            policy = Secondary(align(b),fraction)
            result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,trace=True,strict_volume=True,secondary=policy)
            assert abs(result.end.iat[0]-curve[-1])<1e-5
            rows.append(dict(slip=slip,fraction=fraction,bank_shares=policy.shares,blocked=policy.blocked,
                             income=policy.income,**result.iloc[0].to_dict()))
            trades.to_csv(OUT/f'primary_{slip}_{fraction}.csv',index=False)
            if fraction:
                pd.DataFrame(policy.orders).to_csv(OUT/f'bank_{slip}_{fraction}.csv',index=False)
    pd.DataFrame(rows).to_csv(OUT/'continuous.csv',index=False)


def recent():
    frames = []
    for code,b in cost.new_samples():
        if code!=BANK:
            assert len(b['days'])==473
            frames.append(evaluate(code,b,'recent',[0],473))
    pd.concat(frames,ignore_index=True).to_csv(OUT/'recent.csv',index=False)


def audit():
    b = cost.load(add_new=True)
    bank = align(b)
    ledger = []
    for row in pd.read_csv(OUT/'continuous.csv').itertuples():
        balance = np.zeros_like(b['mark'],dtype=float)
        balance[0,0] = 2141.58
        stocks = np.zeros_like(balance)
        direct = 0.
        for name,bars,qty,minute in [('primary',b,'quantity',5),('bank',bank,'qty',1)]:
            if name=='bank' and not row.fraction:
                continue
            trades = pd.read_csv(OUT/f'{name}_{row.slip}_{row.fraction}.csv',dtype={'day':str})
            days = pd.Index(bars['days']).get_indexer(trades.day)
            assert min(days)>=0
            changes = np.zeros_like(balance)
            changes[days,minute] = trades[qty]
            flow = -trades[qty]*trades.price-trades.fee
            balance[days,minute] += flow.to_numpy()
            initial = 200 if name=='primary' else 0
            held = initial+changes.cumsum().reshape(changes.shape)
            income = np.r_[initial,held[:-1,-1]]*bars['div']
            balance[:,0] += income
            stocks += held*bars['mark']
            if name=='bank':
                direct = flow.sum()+income.sum()+held[-1,-1]*bars['mark'][-1,-1]
        cash = balance.cumsum()
        assert cash.min()>=0
        curve = np.r_[2141.58+200*b['open'][0,0],cash+stocks.ravel()]
        dd = (1-curve/np.maximum.accumulate(curve)).max()
        assert abs(curve[-1]-row.end)<1e-5 and abs(dd-row.dd)<1e-9
        ledger.append(dict(slip=row.slip,fraction=row.fraction,end=curve[-1],direct=direct,dd=dd))
    frame = pd.DataFrame(ledger)
    frame['residual'] = frame.end-frame.groupby('slip').end.transform('first')-frame.direct
    frame.to_csv(OUT/'audit.csv',index=False)
    print(frame)


def sensitivity():
    b = cost.load(add_new=True)
    bank = align(b)
    rows = []
    for cash in [2121.58,2141.58,2161.58]:
        for slip in [0,1,2]:
            for fraction in [0.,.5,1.]:
                policy = Secondary(bank,fraction)
                result = cost.run(b,cost.PARAMS,cash_start=cash,slip=slip,trace=True,
                                  strict_volume=True,secondary=policy)[0]
                rows.append(dict(cash=cash,slip=slip,fraction=fraction,**result.iloc[0].to_dict()))
    data = pd.DataFrame(rows)
    data.to_csv(OUT/'sensitivity.csv',index=False)
    print(data.pivot(index=['cash','slip'],columns='fraction',values='end').round(2))


def report():
    for group,n in [('sample',109*32),('fresh',107*32),('recent',221),('fiber',55)]:
        d = pd.read_csv(OUT/(group+'.csv'))
        assert len(d)==4*n and not d.duplicated(['code','start','slip','fraction']).any()
        print(group,d.groupby(['slip','fraction']).agg(dict(base='mean',net='mean',base_dd='mean',dd='mean',
              orders='sum',blocked='sum',missed='sum',rebuys='sum')).to_string())
    print(pd.read_csv(OUT/'continuous.csv')[['slip','fraction','net','dd','end','shares','bank_shares','blocked']])


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'collect':collect,'study':study,'recent':recent,'fresh':fresh,'audit':audit,
     'sensitivity':sensitivity,'report':report}[sys.argv[1]]()
