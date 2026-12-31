"""Five predeclared parameter comparisons, followed by one holdout evaluation.

python -m Stragety.RedisQMT.ReboundReversal.research.annual50_study
Keeps capital 2500, costs, one position and original stock/minute signals.
"""
import contextlib
import json
import sys
from pathlib import Path

from . import replay

ROOT=replay.ROOT
BASE=replay.OUT
OUT=ROOT/'output/analysis/rebound_annual50_20261117'
VARIANTS=(('risk1_half',.01,.5,False),('risk2_half',.02,.5,False),
          ('risk1_full',.01,1.,False),('risk2_full',.02,1.,False),
          ('risk2_full_volume',.02,1.,True))


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    plans=json.loads((BASE/'plans.json').read_text(encoding='utf-8'))
    days=list(plans)
    declaration=dict(capital=2500,annual_target=.5,annual_sessions=244,
        train=days[:40],holdout=days[40:],variants=VARIANTS,
        selection='highest train net return with minute drawdown <=15%; no post-holdout reselection',
        limitations='Existing 60-day sample already examined for baseline; not independent prospective out-of-sample. Historical ST status unverified.')
    path=OUT/'declaration.json'
    if path.exists() and json.loads(path.read_text(encoding='utf-8'))!=json.loads(json.dumps(declaration)):
        raise ValueError('Existing experiment declaration differs; do not overwrite')
    path.write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    archive=replay.Archive()
    sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    assert load_client_config()['redis_config']['transport']=='pipe'
    trader,data=configure()
    print('PIPE',trader.client.call('ping'),flush=True)
    original_trigger=replay.policy.minute_trigger
    rows=[]
    def run_variant(name,risk,weight,volume,section,selected_days):
        folder=OUT/f'{name}_{section}'
        folder.mkdir(parents=True,exist_ok=True)
        # All profiles share the same frozen minute files and auction audit.
        # A junction is unnecessary: the replay receives the base cache while
        # save() redirects generated results into this experiment directory.
        old_save=replay.save
        def save(filename,value):
            (folder/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        replay.save=save
        replay.policy.RISK=risk
        replay.policy.INITIAL_WEIGHT=weight
        def trigger(frame):
            return original_trigger(frame) and (not volume or frame.volume.iloc[-1]>=frame.volume.iloc[-16:-1].mean()*2.5)
        replay.policy.minute_trigger=trigger
        original_sessions=archive.sessions
        archive.sessions=list(selected_days)
        try:
            with (folder/'run.log').open('w',encoding='utf-8') as output,contextlib.redirect_stdout(output):
                replay.replay(archive,{d:plans[d] for d in selected_days},2500.,.001,data,output=folder)
            summary=json.loads((folder/'summary_2500_0.001.json').read_text(encoding='utf-8'))
            summary.update(name=name,section=section,risk=risk,initial_weight=weight,volume25=volume,
                annualized_pct=((summary['ending_equity']/2500)**(244/len(selected_days))-1)*100)
            save('result.json',summary)
            print('RESULT',json.dumps(summary),flush=True)
            return summary
        finally:
            archive.sessions=original_sessions
            replay.save=old_save
    for variant in VARIANTS:
        rows.append(run_variant(*variant,'train',days[:40]))
    eligible=[row for row in rows if row['max_minute_drawdown_pct']<=15]
    winner=max(eligible,key=lambda row:row['return_pct']) if eligible else None
    result=dict(training=rows,selected=winner)
    if winner:
        variant=next(v for v in VARIANTS if v[0]==winner['name'])
        result['holdout']=run_variant(*variant,'holdout',days[40:])
        result['continuous']=run_variant(*variant,'continuous',days)
    (OUT/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
