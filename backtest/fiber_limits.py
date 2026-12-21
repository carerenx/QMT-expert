"""Rolling 480-session accounts. See DayT_v0669_PositionLimit.md."""
from concurrent.futures import ProcessPoolExecutor
import sys

import numpy as np
import pandas as pd

from backtest.fiber_starts import SOURCE, OUT as PRIOR, starts, LENGTH, cost
from Stragety.MiniQMT_Stragety.DayT.DayT_v0669_PositionLimit import RULES, PositionLimit

OUT = SOURCE/'limits'


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv'),dtype={'start':str,'end':str}).set_index(['start','slip'])
    return evaluate(code,b,prior,starts(b['days']),LENGTH)


def evaluate(code,b,prior,indices,length):
    history = b['history']
    above = (history >= history.rolling(20).mean()).to_numpy()[59:]
    assert len(above)==len(b['days']) and history.index.min()>='20200101'
    rows = []
    for start in indices:
        end = start+length
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        initial = 2141.58+200*b['open'][start,0]
        day = b['days'][start]
        for slip in [0,1]:
            old = prior.loc[(day,slip)]
            assert old.end==b['days'][end-1]
            assert old.code==code
            row = dict(start=day,slip=slip,**old.to_dict())
            for rule in RULES:
                policy = PositionLimit(rule,above,initial)
                result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,slip=slip,
                                               trace=True,strict_volume=True,timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.hold.iat[0]-old.hold)<1e-8 and abs(curve[-1]-result.end.iat[0])<1e-5
                if rule.startswith('fixed'):
                    assert trades.shares.le(int(rule[-3:])).all()
                row[rule] = result.net.iat[0]
                row[rule+'_dd'] = result.dd.iat[0]
                row[rule+'_fills'] = len(trades)
            rows.append(row)
    assert len(rows)==len(prior)
    return pd.DataFrame(rows)


def codes():
    audit = pd.read_csv(SOURCE/'audit.csv')
    return ['601869.SH']+audit.query("status=='valid'").code.tolist()


def recent():
    base = pd.read_csv(cost.ROOT/'carry'/'validate.csv').query('horizon==-1')
    base = base[['code','slip','net','dd','hold']].rename(columns={'net':'base','dd':'base_dd'})
    base = base.assign(start='20250102',end='20261215').set_index(['start','slip'])
    assert base.code.nunique()==222 and set(base.code).isdisjoint(codes()[1:])
    frames = []
    for code,b in cost.new_samples():
        assert len(b['days'])==473 and b['div'][0]==0
        frames.append(evaluate(code,b,base[base.code==code],[0],473))
    data = pd.concat(frames,ignore_index=True)
    assert len(data)==444 and not data.duplicated(['code','slip']).any()
    data.to_csv(OUT/'recent.csv',index=False)
    print(data.groupby('slip')[['base',*RULES,'base_dd',*[r+'_dd' for r in RULES]]].mean().T)


def study():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as pool:
        for i,frame in enumerate(pool.map(replay,codes())):
            frame.to_csv(OUT/(frame.code.iat[0]+'.csv'),index=False)
            if i%10==0:
                print(i,flush=True)


def report():
    data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in codes()],ignore_index=True)
    assert not data.duplicated(['code','start','slip']).any()
    for name,group in data.groupby(np.where(data.code=='601869.SH','fiber','sample')):
        assert group.groupby(['slip','start']).size().eq(1 if name=='fiber' else 109).all()
        monthly = group.groupby(['slip','start']).mean(numeric_only=True).reset_index()
        assert len(monthly)==(110 if name=='fiber' else 64)
        monthly.to_csv(OUT/(name+'_monthly.csv'),index=False)
        rows = []
        for slip,d in monthly.groupby('slip'):
            for rule in ('hold','limited','base')+RULES:
                delta = d[rule]-d.base
                rows.append(dict(slip=slip,rule=rule,net=d[rule].mean(),dd=d[rule+'_dd'].mean(),
                                 median_delta=delta.median(),wins=sum(delta>1e-9),losses=sum(delta< -1e-9)))
        summary = pd.DataFrame(rows)
        summary.to_csv(OUT/(name+'_summary.csv'),index=False)
        print(name,summary.round(6).to_string(index=False))


if __name__=='__main__':
    {'study':study,'report':report,'recent':recent}[sys.argv[1]]()
