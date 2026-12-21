"""Offline cash floors. See DayT_v0670_CashFloor.md."""
from concurrent.futures import ProcessPoolExecutor
import sys
import numpy as np
import pandas as pd

from backtest.fiber_limits import codes, cost, SOURCE, OUT as PRIOR, starts, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0670_CashFloor import RULES, CashFloor

OUT = SOURCE/'floor'


def evaluate(code,b,baseline,indices,length):
    assert b['history'].index.min()>='20200101' and len(b['history'])==len(b['days'])+59
    rows = []
    for start in indices:
        end = start+length
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        day = b['days'][start]
        initial = 2141.58+200*b['open'][start,0]
        for slip in [0,1]:
            old = baseline.loc[(day,slip)]
            assert old.code==code and old.end==b['days'][end-1]
            for rule in RULES:
                policy = CashFloor(rule,initial,2141.58)
                result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=end,slip=slip,
                                               trace=True,strict_volume=True,timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.hold.iat[0]-old.hold)<1e-8 and abs(curve[-1]-result.end.iat[0])<1e-5
                rows.append(dict(code=code,start=day,slip=slip,rule=rule,base=old.base,base_dd=old.base_dd,
                                 net=result.net.iat[0],dd=result.dd.iat[0],cash_ratio=policy.cash_ratio/length,
                                 gain_seen=policy.protected>0,reduced=policy.reductions))
    assert len(rows)==len(baseline)*len(RULES)
    return pd.DataFrame(rows)


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv'),dtype={'start':str,'end':str}).set_index(['start','slip'])
    return evaluate(code,b,prior,starts(b['days']),LENGTH)


def study():
    with ProcessPoolExecutor(max_workers=8) as pool:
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
    data = pd.concat(frames,ignore_index=True)
    assert data.code.nunique()==222
    data.to_csv(OUT/'recent.csv',index=False)


def report():
    all_stocks = codes()
    for group,stocks in [('fiber',all_stocks[:1]),('sample',all_stocks[1:]),('recent',['recent'])]:
        data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in stocks],ignore_index=True)
        assert not data.duplicated(['code','start','slip','rule']).any()
        assert data.groupby(['rule','slip','start']).size().eq(222 if group=='recent' else len(stocks)).all()
        monthly = data.groupby(['slip','rule','start']).mean(numeric_only=True).reset_index()
        monthly['delta'] = monthly.net-monthly.base
        monthly['win'] = monthly.delta>1e-9
        monthly.to_csv(OUT/(group+'_monthly.csv'),index=False)
        summary = monthly.groupby(['slip','rule']).mean(numeric_only=True).drop(columns='start')
        print(group,summary.round(6).to_string())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'study':study,'recent':recent,'report':report}[sys.argv[1]]()
