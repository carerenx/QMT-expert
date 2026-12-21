"""First activation risk study. See DayT_v0673_PreArm.md."""
from concurrent.futures import ProcessPoolExecutor
import sys
import numpy as np
import pandas as pd
from backtest.fiber_limits import codes, cost, SOURCE, OUT as PRIOR, starts, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0673_PreArm import PreArm, RULES, signals

OUT = SOURCE/'prearm'


def evaluate(code,b,prior,indices,length):
    flags = signals(b['history'])
    assert len(flags)==len(b['days']) and b['history'].index.min()>='20200101'
    rows = []
    for start in indices:
        end = start+length
        hits = np.flatnonzero(flags[start:end,0])
        stop = start+int(hits[0]) if len(hits) else end
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        day = b['days'][start]
        for slip in [0,1]:
            old = prior.loc[(day,slip)]
            assert old.code==code and old.end==b['days'][end-1]
            row = dict(code=code,start=day,slip=slip,base=old.base,base_dd=old.base_dd,
                       days=stop-start,never=stop==end)
            if slip==0:
                base,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,trace=True,strict_volume=True)
                assert abs(base.net.iat[0]-old.base)<1e-9 and abs(base.dd.iat[0]-old.base_dd)<1e-9
                before = curve[:1+240*(stop-start)]
                row['early_dd'] = (1-before/np.maximum.accumulate(before)).max()
                row['early_net'] = before[-1]/before[0]-1
                row['early_low'] = (np.argmax(1-curve/np.maximum.accumulate(curve))<len(before)
                                    and old.base_dd>0)
            for rule in RULES:
                policy = PreArm(rule,flags,stop)
                net = old.base
                dd = old.base_dd
                if flags[start:stop,1].any():
                    result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,slip=slip,
                                                   trace=True,strict_volume=True,timing=policy)
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    assert abs(result.end.iat[0]-curve[-1])<1e-5 and abs(result.hold.iat[0]-old.hold)<1e-8
                    net = result.net.iat[0]
                    dd = result.dd.iat[0]
                row[rule] = net
                row[rule+'_dd'] = dd
                row[rule+'_entries'] = policy.entries
            rows.append(row)
    return pd.DataFrame(rows)


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv'),dtype={'start':str,'end':str}).set_index(['start','slip'])
    return evaluate(code,b,prior,starts(b['days']),LENGTH)


def study():
    with ProcessPoolExecutor(max_workers=10) as pool:
        for i,frame in enumerate(pool.map(replay,codes())):
            frame.to_csv(OUT/(frame.code.iat[0]+'.csv'),index=False)
            if i%10==0:
                print(i,flush=True)


def recent():
    prior = pd.read_csv(PRIOR/'recent.csv',dtype={'start':str,'end':str}).set_index(['start','slip'])
    frames = []
    for code,b in cost.new_samples():
        assert len(b['days'])==473 and b['div'][0]==0
        frames.append(evaluate(code,b,prior[prior.code==code],[0],473))
    pd.concat(frames,ignore_index=True).to_csv(OUT/'recent.csv',index=False)


def report():
    pool = codes()
    for group,stocks,n,months in [('fiber',pool[:1],1,55),('sample',pool[1:],109,32),('recent',['recent'],222,1)]:
        data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in stocks],ignore_index=True)
        assert not data.duplicated(['code','slip','start']).any()
        assert len(data)==2*n*months and data.groupby(['slip','start']).size().eq(n).all()
        zero = data.query('slip==0')
        print(group,zero[['days','never','early_dd','early_net','early_low']].astype(float).mean())
        monthly = data.groupby(['slip','start']).mean(numeric_only=True).reset_index()
        monthly.to_csv(OUT/(group+'_monthly.csv'),index=False)
        print(monthly.groupby('slip')[['base',*RULES,'base_dd',*[r+'_dd' for r in RULES]]].mean().T)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'study':study,'recent':recent,'report':report}[sys.argv[1]]()
