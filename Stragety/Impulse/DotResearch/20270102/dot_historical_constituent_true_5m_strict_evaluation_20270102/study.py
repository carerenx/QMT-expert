from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_constituent_true_5m_strict_evaluation_20270102';O.mkdir(exist_ok=True)
A=R/'dot_historical_constituent_true_5m_audit_20270102';E=R/'dot_historical_constituent_true_5m_execution_20270102'
M=pd.read_csv(A/'matrix_manifest.csv');Q=pd.read_csv(A/'daily_audit.csv')
B=Q.groupby(['event','group']).agg(invalid_bars=('invalid_bars','sum')).reset_index().rename(columns={'event':'date'})
M=M.merge(B,on=['date','group'],validate='one_to_one')
M['strict_full']=M.clean&(M.active_days==M.strict_days)
M['strict_no_invalid']=M.strict_full&(M.invalid_bars==0)
M.to_csv(O/'audit_group_quality.csv',index=False)
D=pd.read_csv(E/'summary.csv').merge(M[['date','group','strict_full','strict_no_invalid']],on=['date','group'],validate='many_to_one')
T=pd.read_csv(E/'paired_index.csv');C=M.groupby('date')[['strict_full','strict_no_invalid']].all().reset_index();T=T.merge(C,on='date',validate='many_to_one')
T.to_csv(O/'paired_index_quality.csv',index=False)
out=[];ci=[]
for key,W in T.groupby(['mode','capital','scenario']):
 for label,Q in [('fresh_regular',W[W.fresh]),('fresh_strict',W[W.fresh&W.strict_full]),('fresh_strict_no_invalid',W[W.fresh&W.strict_no_invalid])]:
  for c,V in [('all',Q),('2020',Q[Q.cohort=='2020_extra']),('2021_2023',Q[(Q.date>='2021-01-01')&(Q.date<'2024-01-01')]),('2024_plus',Q[Q.date>='2024-01-01']),('late',Q[Q.cohort=='late_5m'])]:
   if V.empty:continue
   for p in ['state','equal','ret_hs300','ret_zz500']:
    delta=(V[p]-V.original).to_numpy();out.append(dict(mode=key[0],capital=key[1],scenario=key[2],quality=label,period=c,policy=p,dates=len(V),candidate=V[p].mean(),original=V.original.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'paired_quality_summary.csv',index=False)
P=pd.read_csv(E/'paired_budget.csv').merge(M[['date','group','strict_full','strict_no_invalid']],on=['date','group'],validate='many_to_one')
P=P[P.fresh];out=[]
for key,W in P.groupby(['mode','capital','scenario','policy']):
 for label,Q in [('fresh_regular',W),('fresh_strict',W[W.strict_full]),('fresh_strict_no_invalid',W[W.strict_no_invalid])]:
  for c,V in [('all',Q),('narrow',Q[~Q.broad]),('broad',Q[Q.broad])]:
   if V.empty:continue
   a=V.groupby('date')[['delta','dd_delta']].mean();d=a.delta.to_numpy();out.append(dict(mode=key[0],capital=key[1],scenario=key[2],policy=key[3],quality=label,scope=c,dates=len(a),groups=len(V),delta=d.mean(),risk_delta=a.dd_delta.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'budget_quality_summary.csv',index=False)
S=pd.read_csv(O/'paired_quality_summary.csv');print(S.query("capital==50000 and scenario=='joint' and period=='all' and policy=='state'").to_string(index=False))
print(M.groupby('fresh')[['clean','strict_full','strict_no_invalid']].sum().to_string());print('mark quality',D.all_held_5m_marked.value_counts().to_dict())
print(pd.read_csv(O/'budget_quality_summary.csv').query("capital==50000 and scenario=='joint' and mode=='dip' and policy=='half_narrow' and scope=='narrow'").to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(groups=len(M),regular=int(M.clean.sum()),strict=int(M.strict_full.sum()),no_invalid=int(M.strict_no_invalid.sum()),fresh_regular=int((M.fresh&M.clean).sum()),fresh_strict=int((M.fresh&M.strict_full).sum()),fresh_no_invalid=int((M.fresh&M.strict_no_invalid).sum()),strict_pair_dates=int(T[T.fresh&T.strict_full].date.nunique()),no_invalid_pair_dates=int(T[T.fresh&T.strict_no_invalid].date.nunique()),fully_marked=int(D.all_held_5m_marked.sum()),paths=len(D)),indent=2))
