from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_sector_systemic_dip_budget_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_sector_etf_actual_daily_source_20270102';N=R/'research/dot_pulse_multi_hypothesis_acceptance_20270102';M=R/'research/dot_pulse_pool_transfer_prequential_20270102'
protocol=dict(scope='New fixed systemic-dip proxy from independently verified six actual Industry ETF sources, previous five trading-day economic close change, >=5/6 negatives = sector-systemic. Full actual market prior b5<=20% broad original. Apply same existing exact half-initial-risk executions only, no new targets. Four simple policies base/old narrow/sector narrow-only/strict agreement narrow (both full-market narrow and fewer than5 sector declines)/union narrow. Existing universal half execution used if available; if only narrow exact candidate exists, evaluate agreement restoration when old gate already halved; sector/union expanded dates missing are explicit uncovered, not zero. Compare original/external pools and 1m/actual5m separate, same-date cross-pool means and block bootstrap, trim best3 distinct dates, not independent dates per pool. No threshold scan, no future quote use. This tests sector ETF broadness as risk budget proxy, not new exact continuous account. 2020 broad dip dates with no universal half actual paths remain excluded.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=pd.read_csv(P/'adjusted_daily.csv',dtype={'code':str});cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)};codes=['512000','512480','512170','512660','512690','512800'];X=A.pivot(index='date',columns='code',values='signal_index').reindex(index=cal,columns=codes);r=X.pct_change(5,fill_method=None).where(X.rolling(6,min_periods=6).count()==6);Br=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal)
state=[]
for j in range(7,len(cal)):
 u=r.iloc[j-1]
 if u.isna().any() or not np.isfinite(Br.b5.iloc[j-1]):continue
 b=Br.b5.iloc[j-1];negative=int((u<0).sum());state.append(dict(date=cal[j],prior=cal[j-1],b5=b,broad=b<=.2,sector_negatives=negative,sector_systemic=negative>=5,sector_mean=u.mean(),sector_disp=u.std(),sector_min=u.min(),sector_max=u.max()))
S=pd.DataFrame(state);S.to_csv(O/'daily_sector_systemic.csv',index=False)
# Native 282 standardized pairs.
J=pd.read_csv(N/'standardized_pairs.csv').query("mode=='dip' and candidate in ['budget_half_narrow','budget_uniform_half','budget_all_half']").copy();J['group']='original';J=J.rename(columns={'res':'bar','candidate':'arm'});J['period']='native_'+J.period
# External 292 paired exact panels (exclude original to avoid duplicate). Uniform half and narrow only.
K=pd.read_csv(M/'paired_panel.csv').query("group!='original' and arm in ['budget_half_narrow','budget_uniform_half','budget_all_half']").copy();K['period']='external_'+K.period
V=pd.concat([J[['period','bar','date','group','capital','scenario','arm','base','delta','dd_delta']],K[['period','bar','date','group','capital','scenario','arm','base','delta','dd_delta']]],ignore_index=True)
# Map native exact scenario aliases separately; aggregate only matching actual source.
rows=[];missing=[];conflicts=[]
for key,T in V.groupby(['period','bar','date','group','capital','scenario']):
 if (S.date==key[2]).sum()!=1:missing.append(dict(period=key[0],date=key[2],group=key[3],capital=key[4],scenario=key[5],reason='prior sector source incomplete'));continue
 z=S[S.date==key[2]].iloc[0];W=T.set_index('arm');assert W.index.is_unique
 if 'budget_half_narrow' not in W.index:continue
 b=W.loc['budget_half_narrow'];narrow=not z.broad;wide=bool(z.sector_systemic)
 u=W.loc['budget_uniform_half'] if 'budget_uniform_half' in W.index else W.loc['budget_all_half'] if 'budget_all_half' in W.index else None
 if u is not None and abs(b.delta-(u.delta if narrow else 0))>1e-8:conflicts.append(dict(period=key[0],date=key[2],group=key[3],capital=key[4],scenario=key[5],narrow=narrow,existing=b.delta,expected=float(u.delta if narrow else 0)))
 for pol,half in [('old_narrow',narrow),('agreement_narrow',narrow and not wide),('sector_only',not wide),('union_narrow',narrow or not wide)]:
  if not half:d=0.;dd=0.;available=True
  elif u is not None:d=float(u.delta);dd=float(u.dd_delta);available=True
  elif narrow:d=float(b.delta);dd=float(b.dd_delta);available=True
  else:d=np.nan;dd=np.nan;available=False
  rows.append(dict(period=key[0],bar=key[1],date=key[2],group=key[3],capital=key[4],scenario=key[5],policy=pol,broad=z.broad,sector_systemic=wide,sector_negatives=z.sector_negatives,half=half,available=available,base=b.base,delta=d,dd_delta=dd,old_delta=b.delta))
T=pd.DataFrame(rows);T.to_csv(O/'exact_pairs.csv',index=False);pd.DataFrame(missing,columns=['period','date','group','capital','scenario','reason']).to_csv(O/'source_missing.csv',index=False);pd.DataFrame(conflicts).to_csv(O/'old_consistency.csv',index=False)
out=[]
for key,W in T.groupby(['period','bar','capital','scenario','policy']):
 for scope,Q in [('all',W),('broad',W[W.broad]),('narrow',W[~W.broad])]:
  if Q.empty:continue
  a=Q[Q.available].groupby('date').agg(delta=('delta','mean'),base=('base','mean'),dd=('dd_delta','mean'),old=('old_delta','mean'),half=('half','mean'));q=a.delta.to_numpy();z=q-a.old.to_numpy()
  if len(q)==0:continue
  out.append(dict(period=key[0],bar=key[1],capital=key[2],scenario=key[3],policy=key[4],scope=scope,dates=len(a),possible_dates=Q.date.nunique(),paths=len(Q),available_paths=Q.available.sum(),base=a.base.mean(),candidate=(a.base+a.delta).mean(),delta=q.mean(),vs_old=z.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,vs_old_trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,dd_delta=a.dd.mean(),half=a.half.sum()))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False)
# Economic base states and classification disagreement on unique dates; 2020 dip coverage not assumed.
E=T.drop_duplicates('date')[['date','broad','sector_systemic','sector_negatives']];E.to_csv(O/'event_classification.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paired_paths=len(T),available_paths=int(T.available.sum()),unique_dates=T.date.nunique(),old_rule_consistency_conflicts=len(conflicts),state_missing=len(missing),full_market_broad=int(E.broad.sum()),sector_systemic=int(E.sector_systemic.sum()),disagree=int((E.broad!=E.sector_systemic).sum())),indent=2));print((O/'result.json').read_text());print(U.query("capital==50000 and scenario in ['strict','joint'] and scope=='all'")[['period','bar','scenario','policy','dates','candidate','delta','vs_old','trim3','dd_delta','half']].round(5).to_string(index=False),flush=True)

boot=[]
for key,W in T.groupby(['period','bar','capital','scenario','policy']):
 V=W[W.available].groupby('date').agg(delta=('delta','mean'),old=('old_delta','mean'))
 if len(V)<8:continue
 for benchmark,z in [('base',V.delta),('old_gate',V.delta-V.old)]:
  g=pd.DataFrame({'g':[di[d]//60 for d in V.index],'delta':z.to_numpy()}).groupby('g').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);b=g[rng.integers(0,len(g),(10000,len(g)))].sum(1);r=b[:,0]/b[:,1];boot.append(dict(period=key[0],bar=key[1],capital=key[2],scenario=key[3],policy=key[4],benchmark=benchmark,dates=len(V),blocks=len(g),delta=z.mean(),lo=np.quantile(r,.025),hi=np.quantile(r,.975)))
pd.DataFrame(boot).to_csv(O/'block_ci.csv',index=False)
