"""Paired replay of v0671. See DayT_v0671_Restore.md."""
from concurrent.futures import ProcessPoolExecutor
import sys

import numpy as np
import pandas as pd

from backtest.fiber_floor import codes, cost, SOURCE, OUT as PRIOR, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0671_Restore import Restore

OUT = SOURCE/'restore'


def evaluate(code,b,prior,length):
    history = b['history']
    assert history.index.min()>='20200101' and len(history)==len(b['days'])+59
    above = (history >= history.rolling(20).mean()).to_numpy()[59:]
    dates = pd.Index(b['days'])
    rows = []
    for old in prior.itertuples():
        start = dates.get_loc(str(old.start))
        end = start+length
        assert old.code==code and end<=len(dates)
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        initial = 2141.58+200*b['open'][start,0]
        for rule in ['restore','trend']:
            policy = Restore(rule,initial,above)
            # Both rules only relax gain50. Until it restricts an order the paths are identical.
            if old.reduced==0:
                assert abs(old.net-old.base)<1e-9 and abs(old.dd-old.base_dd)<1e-9
                net = old.net
                dd = old.dd
            else:
                result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,slip=old.slip,
                                               trace=True,strict_volume=True,timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-5 and len(curve)==240*length+1
                net = result.net.iat[0]
                dd = result.dd.iat[0]
                if code=='601869.SH' and old.start==20240701 and old.slip==0:
                    trades.to_csv(OUT/(rule+'_case.csv'),index=False)
            rows.append(dict(code=code,start=old.start,slip=old.slip,rule=rule,base=old.base,
                             base_dd=old.base_dd,gain50=old.net,gain50_dd=old.dd,net=net,dd=dd,
                             replayed=old.reduced>0,restored=policy.restored,reduced=policy.reduced))
    return pd.DataFrame(rows)


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv')).query("rule=='gain50'")
    return evaluate(code,b,prior,LENGTH)


def study():
    with ProcessPoolExecutor(max_workers=6) as pool:
        for frame in pool.map(replay,codes()):
            frame.to_csv(OUT/(frame.code.iat[0]+'.csv'),index=False)


def recent():
    prior = pd.read_csv(PRIOR/'recent.csv').query("rule=='gain50'")
    frames = []
    for code,b in cost.new_samples():
        assert len(b['days'])==473
        frames.append(evaluate(code,b,prior[prior.code==code],473))
    pd.concat(frames,ignore_index=True).to_csv(OUT/'recent.csv',index=False)


def high():
    from backtest import fiber_buyback, fiber_floor
    base = pd.read_csv(cost.ROOT/'carry'/'high.csv').query('horizon==-1')
    base = base[['code','slip','net','dd','hold']].rename(columns={'net':'base','dd':'base_dd'})
    base = base.assign(start='20250102',end='20261215').set_index(['start','slip'])
    frames = []
    for code,b in fiber_buyback.high_samples():
        assert len(b['days'])==473 and b['div'][0]==0
        old = fiber_floor.evaluate(code,b,base[base.code==code],[0],473)
        frames.append(evaluate(code,b,old.query("rule=='gain50'"),473))
    data = pd.concat(frames,ignore_index=True)
    assert len(data)==96 and data.code.nunique()==24
    data.to_csv(OUT/'high.csv',index=False)
    print(data.groupby(['rule','slip'])[['base','gain50','net','base_dd','gain50_dd','dd']].mean())


def report():
    pool = codes()
    for group,stocks,n,months in [('fiber',pool[:1],1,55),('sample',pool[1:],109,32),('recent',['recent'],222,1)]:
        data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in stocks],ignore_index=True)
        assert not data.duplicated(['code','slip','start','rule']).any()
        assert len(data)==4*n*months and data.groupby(['slip','rule','start']).size().eq(n).all()
        data['override'] = data.restored>0
        monthly = data.groupby(['slip','rule','start']).mean(numeric_only=True).reset_index()
        monthly['delta'] = monthly.net-monthly.base
        monthly['win'] = monthly.delta>1e-9
        monthly.to_csv(OUT/(group+'_monthly.csv'),index=False)
        summary = monthly.groupby(['slip','rule']).mean(numeric_only=True)
        print(group,summary.drop(columns=['start','restored','reduced']).round(6).to_string())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'study':study,'recent':recent,'report':report,'high':high}[sys.argv[1]]()
