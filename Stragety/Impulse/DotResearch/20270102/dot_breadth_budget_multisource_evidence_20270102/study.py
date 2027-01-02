from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_breadth_budget_multisource_evidence_20270102';O.mkdir(exist_ok=True)
protocol=dict(scope='paired actual1m reset studies121/124 and actual5m calibration/new-time studies236/237/244. Never count same event across sources as independent dates. 2020 extension 1m, old 2022-26 1m, same old times 5m calibration separate, late true5m fresh two narrow events not exact1m. Compare half-narrow vs full, uniform-half when available, matched 75% 1m; original and external pools separated. For 1m all equal arms on same clean, settled intersection, exclude abnormal quotes. 5m source group counts not independent date n. Report date-level means, calendar 60 trading day block ci/leave-year, best3 deletion. No strategy parameter change.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));rows=[];sha={}
for nm,period in [('dot_actual_breadth_2020_minute_budget_20270102','2020_extension'),('dot_actual_breadth_minute_budget_20270102','old_exact_1m')]:
 P=R/nm;Q=pd.read_csv(P/'rounds.csv');I=pd.read_csv(P/'invalid_quotes.csv');variants=['base','broad_only'] if period=='2020_extension' else ['base','half_narrow','uniform_half','uniform_75'];Q=Q[Q.variant.isin(variants)].copy();Q=Q[Q['mode']=='dip'] if 'mode' in Q else Q;Q['valid']=Q.settled&~Q.runid.isin(I.runid)
 keys=['start','group','capital','pressure','broad'];W=Q.pivot(index=keys,columns='variant',values=['ret','dd','valid','invested','firstseats']);assert W.shape[0]*len(variants)==len(Q);W=W.dropna()
 W=W[W['valid'].all(axis=1)]
 for k,z in W.iterrows():
  date,g,cap,sc,b=k
  for po in variants[1:]:
   rows.append(dict(period=period,bar='1m',date=date,group=g,capital=cap,scenario=sc,policy=po,broad=bool(b),base=z['ret','base'],candidate=z['ret',po],delta=z['ret',po]-z['ret','base'],dd_delta=z['dd',po]-z['dd','base'],invested=z['invested',po],base_invested=z['invested','base'],first=z['firstseats',po],base_first=z['firstseats','base']))
 sha[nm]=hashlib.sha256((P/'rounds.csv').read_bytes()).hexdigest()
for nm,period,g0 in [('dot_native_old_5m_breadth_budget_20270102','old_5m_calibration','original'),('dot_native_late_5m_breadth_budget_20270102','late_true_5m','original'),('dot_late_5m_external_breadth_budget_20270102','late_true_5m',None)]:
 P=R/nm;Q=pd.read_csv(P/'paired.csv');Q=Q[(Q['mode']=='dip')&Q.policy.isin(['half_narrow','all_half','residual_narrow','all_residual_half'])]
 if 'valid' in Q:Q=Q[Q.valid]
 for z in Q.itertuples():
  rows.append(dict(period=period,bar='5m',date=z.date,group=g0 or z.group,capital=z.capital,scenario=z.scenario,policy=z.policy,broad=z.prior_b5<=.2,base=z.base,candidate=z.candidate,delta=z.delta,dd_delta=z.candidate_dd-z.base_dd,invested=np.nan,base_invested=np.nan,first=getattr(z,'first',getattr(z,'first_seats',np.nan)),base_first=z.base_first))
 sha[nm]=hashlib.sha256((P/'paired.csv').read_bytes()).hexdigest()
# Independent broad dip 11/19: true 1m with seven groups; sizing candidate preserves full, uniform control lowers budget.
P=R/'dot_late_breadth_native_validation_20270102';Q=pd.read_csv(P/'paired_results.csv');assert Q.valid.all() and (Q.settled==1).all() and Q.start.nunique()==1
for z in Q.itertuples():
 d='2026-11-19';g=z.group;cap=z.cash;sc=z.scenario
 rows.append(dict(period='late_exact_1m_broad',bar='1m',date=d,group=g,capital=cap,scenario=sc,policy=z.variant,broad=True,base=z.pct_base/100,candidate=z.pct_reduced/100,delta=z.delta_pct/100,dd_delta=z.dd_delta/100,invested=np.nan,base_invested=np.nan,first=z.first_reduced,base_first=z.first_base))
 if z.variant=='uniform_half':
  rows.append(dict(period='late_exact_1m_broad',bar='1m',date=d,group=g,capital=cap,scenario=sc,policy='half_narrow',broad=True,base=z.pct_base/100,candidate=z.pct_base/100,delta=0.,dd_delta=0.,invested=np.nan,base_invested=np.nan,first=z.first_base,base_first=z.first_base))
sha['dot_late_breadth_native_validation_20270102']=hashlib.sha256((P/'paired_results.csv').read_bytes()).hexdigest()

T=pd.DataFrame(rows);T.to_csv(O/'paired_clean.csv',index=False);T['pool']=np.where(T.group=='original','original','external');B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');di={d:j for j,d in enumerate(B[B.excluded_group==-1].date)};T['j']=T.date.map(di);assert T.j.notna().all();out=[];byd=[]
for (per,cap,sc,pool,po),X in T.groupby(['period','capital','scenario','pool','policy']):
 for scope,Q in [('all',X),('broad',X[X.broad]),('narrow',X[~X.broad])]:
  if Q.empty:continue
  D=Q.groupby(['date','j'])[['base','candidate','delta','dd_delta','invested','base_invested','first','base_first']].mean().reset_index();n=len(D);z=D.delta.to_numpy()
  a=D.groupby(D.j//60).delta.agg(['sum','count']).values;rng=np.random.default_rng(20270102)
  ix=rng.integers(0,len(a),(10000,len(a)));w=a[ix].sum(1);lo,hi=np.quantile(w[:,0]/w[:,1],[.025,.975]) if len(a)>1 else [np.nan,np.nan]
  yrs=sorted(set(D.date.str[:4]));leave=[D[D.date.str[:4]!=y].delta.mean() for y in yrs] if len(yrs)>1 else [np.nan]
  out.append(dict(period=per,capital=cap,scenario=sc,pool=pool,policy=po,scope=scope,dates=n,paths=len(Q),base=D.base.mean(),candidate=D.candidate.mean(),delta=z.mean(),dd_delta=D.dd_delta.mean(),wins=int((z>1e-9).sum()),losses=int((z<-1e-9).sum()),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,ci_low=lo,ci_high=hi,leave_year_min=np.nanmin(leave) if len(yrs)>1 else np.nan,invested=D.invested.mean(),base_invested=D.base_invested.mean(),first=D['first'].mean(),base_first=D.base_first.mean()))
  if scope=='all':
   D=D.assign(period=per,capital=cap,scenario=sc,pool=pool,policy=po);byd.append(D)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);D=pd.concat(byd);D.to_csv(O/'date_level.csv',index=False)
# Directional 1m versus matched old aggregated 5m; identical historical dates (not new evidence).
A=D[(D.period=='old_exact_1m')&(D.pool=='original')&(D.policy=='half_narrow')].copy();A['sc']=A.scenario.map({'strict':'normal','half':'joint'});E=D[(D.period=='old_5m_calibration')&(D.pool=='original')&(D.policy=='half_narrow')].copy();E['sc']=E.scenario
M=A.merge(E,on=['date','capital','sc'],suffixes=('_1m','_5m'),validate='one_to_one');M.to_csv(O/'resolution_pair.csv',index=False)
V=[]
for (cap,sc),Q in M.groupby(['capital','sc']):
 V.append(dict(capital=cap,scenario=sc,dates=len(Q),corr=Q.delta_1m.corr(Q.delta_5m),mae=abs(Q.delta_1m-Q.delta_5m).mean(),same_sign=int((np.sign(Q.delta_1m.round(8))==np.sign(Q.delta_5m.round(8))).sum()),delta_1m=Q.delta_1m.mean(),delta_5m=Q.delta_5m.mean()))
pd.DataFrame(V).to_csv(O/'resolution_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(clean_paired_rows=len(T),unique_dates=T.date.nunique(),source_sha=sha),indent=2));print(S.query("capital==50000 and policy=='half_narrow' and scope in ['all','narrow'] and scenario in ['strict','joint']").round(5).to_string(index=False),flush=True);print(pd.DataFrame(V).round(5).to_string(index=False),flush=True)



