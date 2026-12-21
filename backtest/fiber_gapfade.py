"""Offline paired v0652/v0684 replay. See DayT_v0684_GapFade.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest import fiber_cost as cost
from Stragety.MiniQMT_Stragety.DayT.DayT_v0684_GapFade import session

OUT = cost.ROOT/'gapfade'


def load_sample(group,code,folder):
    if group=='history':
        b = pd.read_pickle(folder/(code+'.pkl'))
    elif group=='recent':
        dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
        cut = cost.recent.source.CUT if folder==cost.recent.source.OUT else cost.recent.staged.CUT
        parts = pd.read_pickle(folder/(code+'.pkl'))
        b = cost.recent.source.prepare(code,*parts[1:],dates,cut)[0]
    else:
        b = cost.load(add_new=True)
    days = b['days']
    assert b['history'].index.min()>='20200101'
    assert np.array_equal(b['history'].index[60:],days[:-1])
    assert len(days)==dict(history=1152,recent=473,fiber=1625)[group]
    assert b['volume'].shape==(len(days),240) and (b['volume'].sum(axis=1)>0).all()
    assert all(np.isfinite(b[key]).all() for key in ['mark','open','previous','volume','div'])
    return b


def evaluate(job):
    group,code,folder = job
    b = load_sample(group,code,folder)
    days = b['days']
    rows = []
    events = []
    for start in ([0,len(days)-242] if group=='fiber' else [0]):
        assert b['div'][start]==0
        for slip in (0,1):
            key = dict(group=group,code=code,start=days[start],end=days[-1],slip=slip)
            base = cost.run(b,cost.PARAMS,start=start,slip=slip,trace=True,strict_volume=True)[0].iloc[0]
            for floor in (100,200):
                legs = []
                def overlay(b,i,cash,slip,settled):
                    orders = session(b,i,cash,slip,settled,floor)
                    if orders:
                        assert settled+orders[0][1]>=floor
                        pnl = sum(q*(b['mark'][i,-1]-p)-fee for _,q,p,fee in orders)
                        legs.append(dict(**key,floor=floor,day=days[i],net_cash=pnl,
                                         sale=orders[0][2],buy=orders[1][2] if len(orders)>1 else None,
                                         closed=len(orders)==2,fees=sum(o[3] for o in orders)))
                    return orders
                result,trades,curve = cost.run(b,cost.PARAMS,start=start,slip=slip,trace=True,
                                               strict_volume=True,intraday=overlay)
                r = result.iloc[0]
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1]-r.end)<1e-5
                if not legs:
                    assert abs(r.net-base.net)<1e-10 and abs(r.dd-base.dd)<1e-10
                direct = sum(x['net_cash'] for x in legs)/curve[0]
                rows.append(dict(**key,floor=floor,base=base.net,net=r.net,dd=r.dd,base_dd=base.dd,
                                 gain=r.net-base.net,risk=r.dd-base.dd,direct=direct,
                                 residual=r.net-base.net-direct,sales=len(legs),
                                 unclosed=sum(not x['closed'] for x in legs)))
                events.extend(legs)
    return rows,events


def cash_check(delta):
    b = cost.load(add_new=True)
    rows = []
    for slip in (0,1):
        for floor in (0,100):
            earned = []
            def overlay(b,i,cash,slip,settled):
                orders = session(b,i,cash,slip,settled,floor)
                earned.extend(q*(b['mark'][i,-1]-p)-fee for _,q,p,fee in orders)
                return orders
            result,trades,_ = cost.run(b,cost.PARAMS,cash_start=2141.58+delta,slip=slip,
                trace=True,strict_volume=True,intraday=overlay if floor else None)
            if delta==0:
                trades.to_csv(OUT/f'fiber_{slip}_{floor}.csv',index=False)
            if not floor:
                base = result.net.iat[0]
            else:
                rows.append(dict(delta=delta,slip=slip,base=base,net=result.net.iat[0],
                                 gain=result.net.iat[0]-base,earned=sum(earned)))
    return rows


def sample_jobs():
    audit = pd.read_csv(cost.history.OUT/'audit.csv')
    jobs = [('history',c,cost.history.OUT) for c in audit[audit.status=='valid'].code]
    for folder in cost.recent.OLD+[cost.recent.OUT]:
        file = 'results.csv' if folder==cost.recent.source.OUT else 'validate.csv'
        jobs.extend(('recent',c,folder) for c in pd.read_csv(folder/file).code.unique())
    jobs.append(('fiber','601869.SH',None))
    return jobs


def main():
    jobs = sample_jobs()
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(evaluate,jobs))
        checks = list(workers.map(cash_check,range(-100,101,10)))
    data = pd.DataFrame([r for rows,_ in results for r in rows])
    events = pd.DataFrame([leg for _,legs in results for leg in legs])
    assert data.groupby('group').code.nunique().to_dict()==dict(history=54,recent=222,fiber=1)
    assert not data.duplicated(['group','code','start','slip','floor']).any()
    assert data.sales.sum()==len(events)
    sensitivity = pd.DataFrame([row for batch in checks for row in batch])
    fiber = data.query("group=='fiber' and floor==100 and start=='20200403'").sort_values('slip')
    assert np.allclose(fiber.gain,sensitivity[sensitivity.delta==0].gain)
    sensitivity.to_csv(OUT/'cash.csv',index=False)
    data['win'] = data.gain>1e-9
    data['loss'] = data.gain< -1e-9
    summary = data.groupby(['group','start','slip','floor']).agg(dict(base='mean',net='mean',gain='mean',
        risk='mean',direct='mean',residual='mean',sales='sum',unclosed='sum',win='sum',loss='sum'))
    data.to_csv(OUT/'accounts.csv',index=False)
    events.to_csv(OUT/'events.csv',index=False)
    summary.to_csv(OUT/'summary.csv')
    print(summary.round(6).to_string())


if __name__=='__main__':
    main()
