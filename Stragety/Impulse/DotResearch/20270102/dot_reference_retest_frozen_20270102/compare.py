from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_reference_retest_frozen_20270102';S=[];stats=[];large=[]
cases=['dot_full_universe_regime_20270102','dot_full_universe_fcf_regime_20270102','dot_listing_age_regime_20270102']
for c in cases:
 a=pd.read_csv(R/c/'paths.csv');b=pd.read_csv(O/c/'paths.csv')
 if 'policy' in a:
  keys=['h','clock','date','group','scope','policy'];metric=['net','etf'];state=['state']
 else:
  keys=['h','clock','date','group','scope','matching'];metric=['young','old','etf'];state=['state']
 assert not a.duplicated(keys).any() and not b.duplicated(keys).any()
 Q=a[keys+metric+state].merge(b[keys+metric+state],on=keys,how='outer',suffixes=('_original','_corrected'),indicator=True,validate='one_to_one');D=Q[Q._merge=='both'].copy();D['state_changed']=D.state_original!=D.state_corrected
 stats.append(dict(study=c,original=len(a),corrected=len(b),matched=len(D),old_only=int((Q._merge=='left_only').sum()),new_only=int((Q._merge=='right_only').sum()),state_changed=int(D.state_changed.sum()),dates_changed=int(D.loc[D.state_changed,'date'].nunique())))
 for m in metric:
  D[m+'_delta']=D[m+'_corrected']-D[m+'_original'];x=D[m+'_delta'];large.append(dict(study=c,metric=m,paths=len(x),changed=int((abs(x)>1e-9).sum()),changed_gt1bp=int((abs(x)>.0001).sum()),changed_gt1pp=int((abs(x)>.01).sum()),max_abs=float(abs(x).max()),mean_abs=float(abs(x).mean())))
 for k,W in D.groupby([x for x in keys if x not in ['date','group']]):
  for per,V in [('early',W[(W.date>='2021-01-01')&(W.date<'2024-01-01')]),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06']),('all',W)]:
   if V.empty:continue
   z=V.groupby('date')[[m+s for m in metric for s in ['_corrected','_original','_delta']]].mean();f=dict(study=c,period=per,dates=len(z),**dict(zip([x for x in keys if x not in ['date','group']],k)))
   for m in metric:f[m+'_old']=z[m+'_original'].mean();f[m+'_new']=z[m+'_corrected'].mean();f[m+'_delta']=z[m+'_delta'].mean()
   S.append(f)
pd.DataFrame(S).to_csv(O/'paired_summary.csv',index=False);pd.DataFrame(stats).to_csv(O/'path_comparison.csv',index=False);pd.DataFrame(large).to_csv(O/'changed_paths_summary.csv',index=False)
print(pd.DataFrame(stats).to_string(index=False));print(pd.DataFrame(large).to_string(index=False,float_format=lambda x:f'{x:.6f}'));print(pd.DataFrame(S).query("period=='all' and scope=='full' and h==40")[['study','clock','policy','dates','net_old','net_new','net_delta']].to_string(index=False,float_format=lambda x:f'{x:.5f}'),flush=True)

