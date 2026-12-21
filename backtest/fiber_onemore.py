"""Offline sizing sensitivity. See DayT_v0685_OneMoreLot.md."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import sys

import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0685_OneMoreLot import session
from Stragety.MiniQMT_Stragety.DayT.DayT_v0686_LotRebound import confirmed

REBOUND = 'rebound' in sys.argv[1:]
OUT = cost.ROOT/('rebound' if REBOUND else 'onemore')


def evaluate(job):
    group,code,folder = job
    b = load_sample(*job)
    days = b['days']
    rows = []
    events = []
    for start in ([0,len(days)-242] if group=='fiber' else [0]):
        assert b['div'][start]==0
        for slip,shares,cash in product([0,1],[100,200,400],[1070.79,2141.58,4283.16]):
            key = dict(group=group,code=code,start=days[start],slip=slip,shares=shares,cash=cash)
            count = len(events)
            def overlay(b,i,balance,slip,settled):
                orders = session(b,i,balance,slip,settled,confirmed if REBOUND else None)
                for minute,qty,price,fee in orders:
                    events.append(dict(**key,day=days[i],minute=cost.history.TIMES[minute],
                                       price=price,fee=fee,balance=balance))
                return orders
            def simulate(policy):
                result,trades,curve = cost.run(b,cost.PARAMS,start=start,slip=slip,shares_start=shares,
                    cash_start=cash,strict_volume=True,trace=True,intraday=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[0]-cash-shares*b['open'][start,0])<1e-6
                assert abs(result.end.iat[0]-curve[-1])<1e-5
                return result.iloc[0]
            base = simulate(None)
            new = simulate(overlay)
            if count==len(events):
                assert abs(new.net-base.net)<1e-10 and abs(new.dd-base.dd)<1e-10
            rows.append(dict(**key,base=base.net,net=new.net,hold=base.hold,base_dd=base.dd,dd=new.dd,
                             gain=new.net-base.net,risk=new.dd-base.dd,added=len(events)-count))
    return rows,events


def report():
    data = pd.read_csv(OUT/'accounts.csv')
    assert data.groupby('group').code.nunique().to_dict()==dict(history=54,recent=222,fiber=1)
    keys = ['group','start','slip','shares','cash']
    assert not data.duplicated(keys+['code']).any() and len(data)==278*18
    ref = pd.read_csv(cost.ROOT/'gapfade'/'accounts.csv').query('floor==100')
    original = data.query('shares==200 and cash==2141.58')
    check = original.merge(ref,on=['group','code','start','slip'],validate='one_to_one')
    assert len(check)==len(original)
    assert (check.base_x-check.base_y).abs().max()<1e-9
    assert (check.base_dd_x-check.base_dd_y).abs().max()<1e-9
    data['wins'] = data.gain>1e-9
    data['losses'] = data.gain< -1e-9
    summary = data.groupby(keys).agg(dict(hold='mean',base='mean',net='mean',gain='mean',
        base_dd='mean',dd='mean',risk='mean',added='sum',wins='sum',losses='sum'))
    summary.to_csv(OUT/'summary.csv')
    grouped = data.groupby(['group','start','slip'])
    totals = grouped.agg(dict(hold='mean',base='mean',net='mean',gain='mean',base_dd='mean',
                              dd='mean',risk='mean',added='sum',wins='sum',losses='sum'))
    totals['active_median'] = data[data.added>0].groupby(['group','start','slip']).gain.median()
    by_code = data.groupby(['group','start','slip','code']).gain.mean()
    totals['without_top_stock'] = by_code.groupby(level=[0,1,2]).apply(lambda s:s.sort_values().iloc[:-1].mean())
    totals.to_csv(OUT/'totals.csv')
    print(totals.round(6).to_string())


if __name__=='__main__':
    if 'report' not in sys.argv[1:]:
        OUT.mkdir(exist_ok=True)
        with ProcessPoolExecutor(max_workers=8) as pool:
            batches = list(pool.map(evaluate,sample_jobs()))
        pd.DataFrame([r for rows,_ in batches for r in rows]).to_csv(OUT/'accounts.csv',index=False)
        pd.DataFrame([e for _,events in batches for e in events]).to_csv(OUT/'events.csv',index=False)
    report()
