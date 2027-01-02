from pathlib import Path
import json,lzma,hashlib,io
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_dynamic_constituent_strict_source_union_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102';H=R/'research/dot_dynamic_constituent_historical_status_transfer_20270102';W=D/'dot_historical_constituent_true_5m_execution_20270102';A=D/'dot_historical_constituent_true_5m_strict_evaluation_20270102'
def read(d,n,**kw):
 p=d/n
 if p.exists():return pd.read_csv(p,**kw)
 m=json.loads((d/(n+'.manifest.json')).read_text());z=lzma.decompress(b''.join((d/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(z).hexdigest()==m['sha256'];return pd.read_csv(io.BytesIO(z),**kw)
G=read(A,'audit_group_quality.csv').query('fresh').copy();H0=read(H,'eligibility.csv')
G=G.merge(H0[['date','group','primary_eligible']],on=['date','group'],how='left',validate='one_to_one');G['hf_strict']=G.primary_eligible.eq(True);G['chosen']=np.where(G.strict_full,'win_strict',np.where(G.hf_strict,'hf_strict','none'));G['chosen_no_invalid']=np.where(G.strict_no_invalid,'win_strict',np.where(G.hf_strict,'hf_strict','none'));G['year']=G.date.str[:4]
G.to_csv(O/'coverage.csv',index=False)
W0=read(W,'summary.csv').query("fresh and settled and all_held_5m_marked and policy in ['base','half_narrow','residual_narrow']").copy().assign(source='win_strict')
H1=read(H,'rounds.csv').query("quality_mode=='strict' and settled and all_held_5m_marked and capital in [30000,50000]").copy().assign(source='hf_strict')
K=['date','group','mode','capital','scenario','policy'];V=pd.concat([W0,H1],ignore_index=True);assert not V.duplicated(K+['source']).any()
# Source selection only strict group source quality, not return, confirmation or realized risk.
allp=[]
for label,field in [('strict_union','chosen'),('strict_no_invalid_union','chosen_no_invalid')]:
 X=V.merge(G[['date','group',field]],on=['date','group'],validate='many_to_one');X=X[X.source==X[field]].copy();X['quality']=label;assert not X.duplicated(K).any();allp.append(X)
U=pd.concat(allp,ignore_index=True)
B=[]
for co,d,n in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102','summary.csv'),('old_exact','dot_native_old_true_5m_calibration_20270102','paired_rounds.csv'),('late_5m','dot_native_late_true_5m_rounds_20270102','summary.csv')]:
 a=read(D/d,n);a['cohort']=co;B.append(a)
B=pd.concat(B);assert B.settled.all() and not B.duplicated(['date','mode','capital','scenario']).any()
B=B[['date','mode','capital','scenario','ret','marked_dd','firstseats']].rename(columns={'ret':'original_ret','marked_dd':'original_dd','firstseats':'original_seats'})
U=U.merge(B,on=['date','mode','capital','scenario'],validate='many_to_one');T=pd.read_csv(R/'data/frozen_targets.csv')[['date','group','state_pool','prior_b5']];U=U.drop(columns=['state_pool'],errors='ignore').merge(T,on=['date','group'],validate='many_to_one')
# ETF same-date actual integer controls only where genuine paired.
E=read(D/'dot_native_pulse_integer_etf_control_20270102','reset_rounds.csv');E=E[E.settled].copy();E['group']=E.arm.astype(str).map({'300':'hs300','500':'zz500'});E=E[E.group.notna()]
U=U.merge(E[['date','group','capital','scenario','ret','marked_dd']].rename(columns={'ret':'etf_ret','marked_dd':'etf_dd'}),on=['date','group','capital','scenario'],how='left',validate='many_to_one')
U['delta_original']=U.ret-U.original_ret;U['delta_etf']=U.ret-U.etf_ret;U.to_csv(O/'union_paths.csv',index=False)
cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
def boot(Z,d):
 q=pd.DataFrame({'b':Z.date.map(di)//60,'d':d}).groupby('b').d.agg(['sum','count']).to_numpy()
 if len(q)<3:return np.nan,np.nan,len(q)
 rng=np.random.default_rng(20270102);v=q[rng.integers(0,len(q),(10000,len(q)))].sum(1);v=v[:,0]/v[:,1];return np.quantile(v,.025),np.quantile(v,.975),len(q)
def periods(W):
 return [('all',W),('2020',W[W.date<'2021-01-01']),('2022_23',W[(W.date>='2022-01-01')&(W.date<'2024-01-01')]),('2024_plus',W[W.date>='2024-01-01']),('late',W[W.date>'2026-08-06'])]
out=[];p=U[U.policy=='base'].copy()
for key,W1 in p.groupby(['quality','mode','capital','scenario','group']):
 for period,W2 in periods(W1):
  for b in ['original','etf']:
   Q=W2[W2[b+'_ret'].notna()]
   if Q.empty:continue
   d=(Q.ret-Q[b+'_ret']).to_numpy();lo,hi,blocks=boot(Q,d)
   out.append(dict(quality=key[0],mode=key[1],capital=key[2],scenario=key[3],group=key[4],period=period,benchmark=b,dates=Q.date.nunique(),candidate=Q.ret.mean(),base=Q[b+'_ret'].mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,lo=lo,hi=hi,blocks=blocks,candidate_dd=Q.marked_dd.mean(),base_dd=Q[b+'_dd'].mean()))
pd.DataFrame(out).to_csv(O/'group_summary.csv',index=False)
rows=[]
for key,W1 in p.groupby(['quality','mode','capital','scenario','date']):
 if set(W1.group)!={'hs300','zz500'}:continue
 X=W1.set_index('group');s=X.state_pool.iloc[0];assert X.state_pool.nunique()==1
 rows.append(dict(quality=key[0],mode=key[1],capital=key[2],scenario=key[3],date=key[4],selected=s,state=X.loc[s,'ret'],both=X.ret.mean(),original=X.original_ret.iloc[0],state_dd=X.loc[s,'marked_dd'],original_dd=X.original_dd.iloc[0],state_etf=X.loc[s,'etf_ret'],source_300=X.loc['hs300','source'],source_500=X.loc['zz500','source']))
Q=pd.DataFrame(rows);Q.to_csv(O/'both_group_pairs.csv',index=False);out=[]
for key,W1 in Q.groupby(['quality','mode','capital','scenario']):
 for period,W2 in periods(W1):
  if W2.empty:continue
  for b in ['both','original','state_etf']:
   V=W2[W2[b].notna()]
   if V.empty:continue
   d=(V.state-V[b]).to_numpy();lo,hi,blocks=boot(V,d);out.append(dict(quality=key[0],mode=key[1],capital=key[2],scenario=key[3],period=period,benchmark=b,dates=V.date.nunique(),state=V.state.mean(),base=V[b].mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,lo=lo,hi=hi,blocks=blocks))
pd.DataFrame(out).to_csv(O/'state_summary.csv',index=False)
# Fixed paired policy variants across same source/group.
B0=p[['quality','date','group','mode','capital','scenario','ret','marked_dd','firstseats']].rename(columns={'ret':'base_ret','marked_dd':'base_dd','firstseats':'base_seats'})
K0=['quality','date','group','mode','capital','scenario']
X=U.merge(B0,on=K0,validate='many_to_one');X['delta']=X.ret-X.base_ret;X['dd_delta']=X.marked_dd-X.base_dd;X.to_csv(O/'budget_pairs.csv',index=False);out=[]
for key,W1 in X[X.policy!='base'].groupby(['quality','mode','capital','scenario','policy']):
 for scope,W2 in [('all',W1),('narrow',W1[W1.prior_b5>.2]),('broad',W1[W1.prior_b5<=.2])]:
  if W2.empty:continue
  A=W2.groupby('date')[['delta','dd_delta']].mean();d=A.delta.to_numpy();out.append(dict(quality=key[0],mode=key[1],capital=key[2],scenario=key[3],policy=key[4],scope=scope,dates=len(A),groups=len(W2),delta=d.mean(),risk_delta=A.dd_delta.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'budget_summary.csv',index=False)
Z=G.groupby('year')[['strict_full','strict_no_invalid','hf_strict']].sum();Z['union']=G[G.chosen!='none'].groupby('year').size();Z['union_no_invalid']=G[G.chosen_no_invalid!='none'].groupby('year').size();Z.to_csv(O/'coverage_year.csv')
r=dict(frozen_groups=len(G),frozen_dates=G.date.nunique(),win_strict=int(G.strict_full.sum()),hf_strict=int(G.hf_strict.sum()),union=int((G.chosen!='none').sum()),union_no_invalid=int((G.chosen_no_invalid!='none').sum()),union_dates=G[G.chosen!='none'].date.nunique(),union_no_invalid_dates=G[G.chosen_no_invalid!='none'].date.nunique(),both_pool_dates=Q[Q.quality=='strict_union'].date.nunique(),both_pool_no_invalid_dates=Q[Q.quality=='strict_no_invalid_union'].date.nunique(),unique_paths=int((U.quality=='strict_union').sum()),late_strict_groups=int(((G.chosen!='none')&(G.date>'2026-08-06')).sum()))
(O/'result.json').write_text(json.dumps(r,indent=2));print(r);print(pd.read_csv(O/'state_summary.csv').query("capital==50000 and scenario=='joint' and period=='all'").round(5).to_string(index=False));print(pd.read_csv(O/'budget_summary.csv').query("capital==50000 and scenario=='joint' and mode=='dip' and scope=='narrow'").round(5).to_string(index=False))
