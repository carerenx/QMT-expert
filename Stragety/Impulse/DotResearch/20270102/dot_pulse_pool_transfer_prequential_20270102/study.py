from pathlib import Path
import pandas as pd,numpy as np,json,lzma,hashlib,io
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_pulse_pool_transfer_prequential_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Cross-pool generalization of previously locked original true1m acute-dip interventions, seven pools with overlapping market events, 19 nominal dates. Candidate sizing (half-narrow, uniform75, uniform50), two size breadth rules, intraday/overnight volatility selection. Only common date-pool-capital-pressure settled paths; source-specific paired deltas (baseline differences audited), no treating same macro date/pool exposures as independent. Exact old 1m train/test chronological, leave one target pool entirely out; prior labels mature after 12+5 trading days. At each future date choose rule maximizing worst capital/stress training mean across date-level averaged OTHER pools, require >=8 distinct completed dates and worst-setting top3 removal positive, otherwise original. Compare raw best without trim. Held-out target pool and chronological heldout simultaneously, pool overlaps remain, so external transfer diagnostic not independent causal validation. Frozen early20–23 selection vs 2024–26 and new actual5m or actual later1m dates only if comparable candidate present, explicitly no new minute reconstruction. Equal date weighting and external pools never multiply time sample. No new strategy/change/order.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));man=[]
def read(n,f):
 p=D/n/f
 if p.exists():b=p.read_bytes()
 else:
  m=json.loads((p.parent/(f+'.manifest.json')).read_text());z=[]
  for x in m['parts']:
   b=(p.parent/x['name']).read_bytes();assert hashlib.sha256(b).hexdigest()==x['sha256'];z.append(b)
  b=lzma.decompress(b''.join(z));assert hashlib.sha256(b).hexdigest()==m['sha256']
 man.append(dict(source=n,file=f,sha=hashlib.sha256(b).hexdigest()));return pd.read_csv(io.BytesIO(b))
cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:j for j,d in enumerate(cal)};rows=[]
n='dot_breadth_budget_multisource_evidence_20270102';A=read(n,'paired_clean.csv');A=A[A.period.isin(['old_exact_1m','late_exact_1m_broad','late_true_5m'])];A=A.rename(columns={'policy':'arm'});A['arm']='budget_'+A.arm;A['source']=n;rows.append(A[['period','bar','date','group','capital','scenario','arm','base','delta','dd_delta','source']])
n='dot_size_cohort_breadth_paired_evidence_20270102';A=read(n,'paired.csv');A=A[A.period.isin(['old_exact_1m','late_exact_1m_broad','late_true_5m'])&A.policy.isin(['both','either'])];A=A.rename(columns={'policy':'arm'});A['arm']='size_'+A.arm;A['source']=n;rows.append(A[['period','bar','date','group','capital','scenario','arm','base','delta','dd_delta','source']])
n='dot_pulse_intraday_overnight_verified_actions_20270102';A=read(n,'paired_aggregate.csv');A=A[A.valid].rename(columns={'variant':'arm','start':'date','pressure':'scenario'});A['arm']='rank_'+A.arm;A['source']=n;A['period']='old_exact_1m';A['bar']='1m';rows.append(A[['period','bar','date','group','capital','scenario','arm','base','delta','dd_delta','source']])
Z=pd.concat(rows,ignore_index=True);assert not Z.duplicated(['period','date','group','capital','scenario','arm']).any();Z.to_csv(O/'paired_panel.csv',index=False);pd.DataFrame(man).to_csv(O/'source_manifest.csv',index=False)
W=Z[Z.period=='old_exact_1m'];groups=sorted(W.group.unique());arms=sorted(W.arm.unique());assert len(groups)==7 and len(arms)==7
V=W.pivot(index=['date','group','capital','scenario'],columns='arm',values='delta').reindex(columns=arms).dropna();all_dates=sorted(W.date.unique());complete_dates=[d for d in all_dates if d in V.index.get_level_values('date') and V.loc[d].shape[0]==7*4];V=V.loc[complete_dates];assert len(complete_dates)>=15
B=W.groupby(['date','group','capital','scenario']).base.agg(['min','max']).reset_index();B['spread']=B['max']-B['min'];B.to_csv(O/'baseline_spread.csv',index=False);choices=[];diag=[];earlychoices=[]
def choose(T):
 M=T.groupby(level=['date','capital','scenario']).mean();n=M.index.get_level_values('date').nunique()
 if n<8:return 'baseline','baseline',0.,0.,n
 mean=M.groupby(level=['capital','scenario']).mean().min(0);raw=mean.idxmax();score=float(mean[raw]);tr=float(M[raw].groupby(level=['capital','scenario']).apply(lambda x:np.sort(x.to_numpy())[:-3].mean()).min());return (raw if score>0 and tr>0 else 'baseline'),raw,score,tr,n
for held in groups:
 train=V[V.index.get_level_values('group')!=held];target=V[V.index.get_level_values('group')==held]
 for date in complete_dates:
  ready=[d for d in complete_dates if di[d]+17<di[date]];T=train.loc[ready] if ready else train.iloc[:0];a,b,score,trim,n=choose(T)
  for (g,cap,sc),z in target.loc[date].groupby(level=['group','capital','scenario']):
   x=float(z[a].iloc[0]) if a!='baseline' else 0.;y=float(z[b].iloc[0]) if b!='baseline' else 0.;choices.append(dict(date=date,heldout=held,capital=cap,scenario=sc,train_dates=n,arm=a,raw_arm=b,train_worst=score,train_trim=trim,delta=x,raw_delta=y))
 # freeze early years with other groups, then late time + entirely held-out pool
 early=[d for d in complete_dates if d<'2024-01-01'];late=[d for d in complete_dates if d>='2024-01-01'];a,b,score,trim,n=choose(train.loc[early]);assert len(late)>0
 for d in late:
  for (g,cap,sc),z in target.loc[d].groupby(level=['group','capital','scenario']):
   earlychoices.append(dict(date=d,heldout=held,capital=cap,scenario=sc,train_dates=n,arm=a,raw_arm=b,train_worst=score,train_trim=trim,delta=float(z[a].iloc[0]) if a!='baseline' else 0.,raw_delta=float(z[b].iloc[0]) if b!='baseline' else 0.))
for a in arms:
 for (cap,sc),T in V[a].groupby(level=['capital','scenario']):
  Y=T.droplevel(['capital','scenario']).unstack('group');ext=Y.drop(columns='original').mean(1);o=Y.original;diag.append(dict(arm=a,capital=cap,scenario=sc,dates=len(Y),original_mean=o.mean(),external_mean=ext.mean(),corr=o.corr(ext),sign_agreement=((o>0)==(ext>0)).mean(),all_pools_positive=int((Y>0).all(1).sum()),all_pools_nonnegative=int((Y>=0).all(1).sum()),groups_positive_average=int((Y.mean(0)>0).sum()),worst_group_mean=Y.mean(0).min()))
pd.DataFrame(diag).to_csv(O/'pool_stability.csv',index=False);C=pd.DataFrame(choices);C.to_csv(O/'prequential_choices.csv',index=False);E=pd.DataFrame(earlychoices);E.to_csv(O/'early_frozen_choices.csv',index=False)
out=[]
for label,Q in [('prequential',C),('early_frozen',E)]:
 for (cap,sc),X in Q.groupby(['capital','scenario']):
  for scope,Y in [('all_groups',X),('held_original',X[X.heldout=='original']),('held_external',X[X.heldout!='original'])]:
   d=Y.groupby('date')[['delta','raw_delta']].mean();out.append(dict(selection=label,capital=cap,scenario=sc,scope=scope,dates=len(d),group_date_paths=len(Y),accepted=int((Y.arm!='baseline').sum()),delta=d.delta.mean(),raw_delta=d.raw_delta.mean(),trim3=np.sort(d.delta.to_numpy())[:-3].mean() if len(d)>3 else np.nan,raw_trim3=np.sort(d.raw_delta.to_numpy())[:-3].mean() if len(d)>3 else np.nan))
# Entire old sample frozen selection (historical chosen, not independent) evaluate actual late reconstructed bars where arm is available.
late=[];old=V
for held in groups:
 a,b,score,trim,n=choose(old[old.index.get_level_values('group')!=held])
 Y=Z[(Z.group==held)&Z.period.isin(['late_exact_1m_broad','late_true_5m'])]
 for key,T in Y.groupby(['period','date','capital','scenario']):
  for c,label in [(a,'robust'),(b,'raw')]:
   q=T[T.arm==c];known=c=='baseline' or len(q)==1
   late.append(dict(heldout=held,period=key[0],date=key[1],capital=key[2],scenario=key[3],policy=label,arm=c,available=known,delta=0. if c=='baseline' else float(q.delta.iloc[0]) if len(q)==1 else np.nan,train_dates=n,train_worst=score,train_trim=trim))
pd.DataFrame(late).to_csv(O/'later_transfer.csv',index=False);U=pd.DataFrame(out);U.to_csv(O/'selection_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(groups=len(groups),candidates=len(arms),nominal_dates=len(all_dates),common_dates=len(complete_dates),complete_paths=len(V),paired_rows=len(Z),prequential_rows=len(C),frozen_rows=len(E),later_rows=len(late),max_baseline_spread=float(B.spread.max())),indent=2));print(U.round(5).to_string(index=False));print(pd.DataFrame(diag).query("capital==50000 and scenario=='strict'").round(5).to_string(index=False));L=pd.DataFrame(late);print(L.groupby(['policy','period']).agg(rows=('delta','size'),available=('available','sum'),mean=('delta','mean')).to_string(),flush=True)

