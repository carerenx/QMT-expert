"""Rolling peak exit study. See DayT_v0672_PeakExit.md."""
from concurrent.futures import ProcessPoolExecutor
import sys
import numpy as np
import pandas as pd
from backtest.fiber_limits import codes, cost, SOURCE, OUT as PRIOR, starts, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0672_PeakExit import RULES, features, targets

OUT = SOURCE/'peak'
if sys.argv[2:] == ['split']:
    OUT = OUT/'split'
    RULES = ('latch','strict')


def evaluate(code,b,prior,indices,length,rules=RULES):
    values = features(b['history'])
    assert len(values)==len(b['days']) and b['history'].index.min()>='20200101'
    rows = []
    for start in indices:
        end = start+length
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        day = b['days'][start]
        base = targets(values,start,end,'base')
        plans = {r:targets(values,start,end,r) for r in rules}
        for slip in [0,1]:
            cache = {}
            if prior is None:
                original = cost.run(local,cost.PARAMS,start=start,end=end,slip=slip,trace=True,strict_volume=True)[0]
                old = original.rename(columns={'net':'base','dd':'base_dd'}).iloc[0]
            else:
                old = prior.loc[(day,slip)]
                assert old.code==code and old.end==b['days'][end-1]
            if start!=indices[0]:
                cache[base.tobytes()] = (old.base,old.base_dd)
            for rule,plan in [('base',base),*plans.items()]:
                key = plan.tobytes()
                if key not in cache:
                    result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,slip=slip,
                                                   trace=True,strict_volume=True,instructions=plan)
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    assert abs(result.end.iat[0]-curve[-1])<1e-5 and abs(result.hold.iat[0]-old.hold)<1e-8
                    cache[key] = (result.net.iat[0],result.dd.iat[0])
                net,dd = cache[key]
                if rule=='base':
                    assert abs(net-old.base)<1e-9 and abs(dd-old.base_dd)<1e-9
                    continue
                rows.append(dict(code=code,start=day,slip=slip,rule=rule,base=old.base,base_dd=old.base_dd,
                                 net=net,dd=dd,changed=key!=base.tobytes()))
    return pd.DataFrame(rows)


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv'),dtype={'start':str,'end':str}).set_index(['start','slip'])
    return evaluate(code,b,prior,starts(b['days']),LENGTH)


def study():
    with ProcessPoolExecutor(max_workers=8) as pool:
        for frame in pool.map(replay,codes()):
            frame.to_csv(OUT/(frame.code.iat[0]+'.csv'),index=False)


def recent():
    prior = pd.read_csv(PRIOR/'recent.csv',dtype={'start':str,'end':str}).set_index(['start','slip'])
    frames = []
    for code,b in cost.new_samples():
        assert len(b['days'])==473 and b['div'][0]==0
        frames.append(evaluate(code,b,prior[prior.code==code],[0],473))
    pd.concat(frames,ignore_index=True).to_csv(OUT/'recent.csv',index=False)


def collect():
    from backtest import fiber_holdout
    folder = OUT/'fresh'
    folder.mkdir(exist_ok=True)
    fiber_holdout.collect(folder,672,pd.read_csv(SOURCE/'codes.csv').code)


def new_stock(code):
    b = pd.read_pickle(OUT/'fresh'/(code+'.pkl'))
    return evaluate(code,b,None,starts(b['days']),LENGTH,['strict'])


def fresh():
    folder = OUT/'fresh'
    audit = pd.read_csv(folder/'audit.csv')
    assert audit.code.tolist()==pd.read_csv(folder/'codes.csv').code.tolist()
    valid = audit.query("status=='valid'").code
    assert set(valid).isdisjoint(codes())
    with ProcessPoolExecutor(max_workers=8) as pool:
        data = pd.concat(pool.map(new_stock,valid),ignore_index=True)
    assert len(data)==len(valid)*64 and not data.duplicated(['code','start','slip']).any()
    data.to_csv(folder/'accounts.csv',index=False)
    monthly = data.groupby(['slip','start']).mean(numeric_only=True)
    monthly.to_csv(folder/'monthly.csv')
    print(monthly.groupby('slip').mean())


def report():
    pool = codes()
    for group,stocks,n,months in [('fiber',pool[:1],1,55),('sample',pool[1:],109,32),('recent',['recent'],222,1)]:
        data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in stocks],ignore_index=True)
        assert not data.duplicated(['code','slip','start','rule']).any()
        assert len(data)==2*len(RULES)*n*months and data.groupby(['slip','rule','start']).size().eq(n).all()
        data['delta'] = data.net-data.base
        monthly = data.groupby(['slip','rule','start']).mean(numeric_only=True).reset_index()
        monthly.to_csv(OUT/(group+'_monthly.csv'),index=False)
        print(group,monthly.groupby(['slip','rule']).mean(numeric_only=True).drop(columns='start').round(6).to_string())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'study':study,'recent':recent,'report':report,'collect':collect,'fresh':fresh}[sys.argv[1]]()
