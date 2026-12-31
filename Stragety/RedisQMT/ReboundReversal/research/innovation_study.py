"""Fixed v2/v3 mechanism comparison; causal daily scan and audited minute replay.

python -m Stragety.RedisQMT.ReboundReversal.research.innovation_study
"""
import contextlib
import json
import sys

import pandas as pd

from . import replay
from .. import ReboundReversal_v2_StrongPullback as v2
from .. import ReboundReversal_v3_PanicReclaim as v3
from Stragety.RedisQMT.A144.core.suspensions import is_suspended

OUT=replay.ROOT/'output/analysis/rebound_innovation_20261117'


def plans_for(archive,policy):
    universe=json.loads((replay.CACHE/'membership.json').read_text(encoding='utf-8'))
    snapshots=universe['snapshots']
    def members(date):
        keys=[key for key in snapshots if key<=date]
        if not keys:
            raise ValueError('No dated membership: '+date)
        return set(snapshots[max(keys)])
    close=pd.DataFrame({code:f.close for code,f in archive.features.items()})
    average=pd.DataFrame({code:f.ma20 for code,f in archive.features.items()})
    breadth={}
    for date in archive.dates:
        if date<min(snapshots):
            continue
        codes=sorted(members(date))
        if close.loc[date,codes].isna().any() or average.loc[date,codes].isna().any():
            raise ValueError('Incomplete breadth: '+date)
        breadth[date]=float(close.loc[date,codes].gt(average.loc[date,codes]).sum()/500)
    benchmark=archive.frames['000905.SH','none']
    gates=policy.market_gate(benchmark,pd.Series(breadth))
    relative=benchmark.close.pct_change(10,fill_method=None)
    plans={}
    for day in archive.sessions:
        dates=[date for date in archive.dates if date<=day][-300:]
        asof=dates[-2]
        current=members(day)
        enabled=bool(gates.get(asof,False))
        candidates={}
        for code in sorted(current):
            f=archive.features[code].loc[:asof].tail(300)
            if f.empty or f.index[-1]!=asof:
                raise ValueError('Stale candidate universe history: '+code+':'+asof)
            row=f.iloc[-1]
            if not enabled or len(f)<250 or row.amount20<1e8 or row.suspended or is_suspended(code,day):
                continue
            reversal=bool(row.reversal and row.ret10>relative.loc[asof])
            if not row.rebound and not reversal:
                continue
            detail=archive.get_instrument_detail(code) or {}
            name=str(detail.get('InstrumentName') or '')
            listing=str(detail.get('OpenDate') or '').split('.')[0]
            if not name or 'ST' in name.upper() or '退' in name or len(listing)!=8 or not listing.isdigit():
                continue
            if sum(listing<=date<day for date in dates)<250:
                continue
            candidates[code]='trend' if reversal else 'rebound'
        plans[day]=dict(dates=dates,enabled=enabled,candidates=candidates)
    return plans


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    declaration=dict(capital=2500,train_days=40,validation_days=20,
        mechanisms=['v2 strong long-term trend with RSI2 pullback and VWAP retest',
                    'v3 five-day panic decline followed by reclaim and higher intraday low'],
        risk=.01,initial_weight=1.,slippage=.001,max_positions=1,
        selection='Best positive training return with minute drawdown <=15%; no validation reselection',
        limitations='Same previously examined 60-day window; historical ST snapshot limitation remains')
    path=OUT/'declaration.json'
    if path.exists() and json.loads(path.read_text())!=declaration:
        raise ValueError('Declaration already differs')
    path.write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    sys.path.insert(0,str(replay.ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    assert load_client_config()['redis_config']['transport']=='pipe'
    _,data=configure()
    original_policy=replay.policy
    original_save=replay.save
    outcomes=[]
    prepared={}
    def run(policy,archive,plans,section,days):
        folder=OUT/f'{policy.STRATEGY}_{section}'
        folder.mkdir(parents=True,exist_ok=True)
        replay.policy=policy
        replay.save=lambda name,value:(folder/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        sessions=archive.sessions
        archive.sessions=days
        try:
            with (folder/'run.log').open('w',encoding='utf-8') as output,contextlib.redirect_stdout(output):
                replay.replay(archive,{day:plans[day] for day in days},2500.,.001,data,output=folder)
            result=json.loads((folder/'summary_2500_0.001.json').read_text())
            result.update(strategy=policy.STRATEGY,section=section,
                annualized_pct=((result['ending_equity']/2500)**(244/len(days))-1)*100)
            replay.save('result.json',result)
            print('RESULT',json.dumps(result),flush=True)
            return result
        finally:
            archive.sessions=sessions
    try:
        for policy in (v2,v3):
            replay.policy=policy
            archive=replay.Archive()
            plans=plans_for(archive,policy)
            (OUT/f'{policy.STRATEGY}_plans.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')
            prepared[policy.STRATEGY]=(policy,archive,plans)
            print('PLANS',policy.STRATEGY,sum(len(p['candidates']) for p in plans.values()),flush=True)
            outcomes.append(run(policy,archive,plans,'train',archive.sessions[:40]))
        eligible=[r for r in outcomes if r['return_pct']>0 and r['max_minute_drawdown_pct']<=15]
        results=dict(training=outcomes)
        if eligible:
            best=max(eligible,key=lambda r:r['return_pct'])
            policy,archive,plans=prepared[best['strategy']]
            results['selected']=best['strategy']
            results['validation']=run(policy,archive,plans,'validation',archive.sessions[40:])
            results['continuous']=run(policy,archive,plans,'continuous',archive.sessions)
        (OUT/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    finally:
        replay.policy=original_policy
        replay.save=original_save


if __name__=='__main__':
    main()
