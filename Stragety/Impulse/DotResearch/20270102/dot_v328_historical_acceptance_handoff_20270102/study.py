from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_v328_historical_acceptance_handoff_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse'
p=SRC/'V328_pools.csv';v=pd.read_csv(p);p0=pd.read_csv(R/'dot_late_exact_jump_threshold_clock_20270102/clock_aggregate.csv');p1=pd.read_csv(R/'dot_jump_threshold_late_15m_proxy_20270102/clock_aggregate.csv')
expected={'2026-09-22':'jump','2026-10-08':'cash','2026-10-09':'dip','2026-10-27':'dip','2026-11-19':'dip','2026-12-31':'cash'};rows=[]
def raw(r10,r3):return 'dip' if r10<-.04 else 'jump' if r3>.025 else 'cash'
for d,s in expected.items():
 a=p0[(p0.date==d)&(p0.threshold==.025)];b=p1[(p1.date==d)&(p1.threshold==.025)]
 assert len(b)==1;z=b.iloc[0]
 r=dict(date=d,native_expected=s,proxy_direction=raw(z.long,z.short),proxy_r10=z.long,proxy_r3=z.short,proxy_r10_low=z.r10_lo,proxy_r10_high=z.r10_hi,proxy_r3_low=z.r3_lo,proxy_r3_high=z.r3_hi,true_minute=False,actual_raw='',actual_possible_actions='',original_condition_confirmed=False)
 if len(a):
  y=a.iloc[0];r.update(true_minute=True,actual_raw=raw(y.r10,y.r3),actual_r10=y.r10,actual_r3=y.r3,actual_possible_actions=y.possible_actions,original_condition_confirmed=raw(y.r10,y.r3)==s)
 rows.append(r)
D=pd.DataFrame(rows);D.to_csv(O/'six_condition_status.csv',index=False)
# Actual 11/19 top5 earlier independently ranked before downloading new paths.
native=v[(v.day=='2026-11-19')&(v['skip']==0)].iloc[0]
actual=json.loads((R/'dot_ths_external_late_rank_20270102/frozen_ranked_targets_local.json').read_text())[0]
assert actual['group']=='original' and native['must'].split()==actual['ranked_targets']
pre=json.loads((R/'dot_ths_v312_late_round_20270102/pretrade_signal.json').read_text());assert pre['ranked_targets']==actual['ranked_targets'] and pre['only_actual']
ev=R/'dot_ths_external_late_replay_20270102';r0=json.loads((ev/'result.json').read_text()) if (ev/'result.json').exists() else {};proof=dict(date=pre['date'],native_v328=actual['ranked_targets'],true_rank=pre['ranked_targets'],eligible=pre['eligible'],true_r10=pre['r10'],true_r3=pre['r3'],identical=True,native_v328_pools_sha=hashlib.sha256(p.read_bytes()).hexdigest(),exact_new_time_v314_path='dot_ths_external_late_replay_20270102',exact_new_time_result=r0)
(O/'target_match.json').write_text(json.dumps(proof,indent=2));(O/'result.json').write_text(json.dumps(dict(required_conditions=6,true_minute_confirmed=int(D.original_condition_confirmed.sum()),remaining_1m=int((~D.true_minute).sum()),target_match=True),indent=2));print(D.to_string(index=False),flush=True)

