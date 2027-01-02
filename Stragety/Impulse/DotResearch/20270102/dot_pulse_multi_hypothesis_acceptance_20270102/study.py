from pathlib import Path
import json,lzma,hashlib,io,itertools
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_pulse_multi_hypothesis_acceptance_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Retrospective family-wise inference across previously archived same-date actual minute pulse research, not a new parameter search or independent sample. Exact old 1m dip 19 dates, separate actual aggregate5m dip 19 old + 3 independent later dates (not 1m), ETF jump 35 date family (2020, old, late). Only original pool and same reset episode IDs; compare 2 capital levels and 2 execution stresses without treating them as independent observations. Standardized alternatives are pre-existing research results: sizing, breadth proxy, minimum-seat gate, exit, ETF control, intra/overnight rank. Exact identical source baselines audited; any discrepancy is retained and each paired delta uses its own baseline (not mixed). Exclude nonsettled paths. 60-trading-session common date blocks preserve shared market shocks and all candidate correlation. Joint block wild sign flip max-t (one-sided FWER and two-sided simultaneous 95% CI) uses equal-date weighted means, clusters less than 5 not inferential; date-specific controls are not independent external validation. No causal statistical significance promise given discovery over same sample.',selection='Separate four capital/stress settings and date-mean across settings; prequential choose candidate maximizing worst-setting mature prior average, require >=8 distinct matured dates and positive training worst-mean and worst drop-top3, otherwise baseline. Maturity hold12+5 for dip, 3+5 for jump; freeze early2022-23 vs later and holdout late. This is retrospective replay of selection logic, not a real-time previously registered rule. Never pool different bar resolutions as independent samples; 2020 and late ETF event grouping reported.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));manifest=[]
def read(n,f):
 p=D/n/f
 if p.exists():b=p.read_bytes()
 else:
  m=json.loads((p.parent/(f+'.manifest.json')).read_text());chunks=[]
  for x in m['parts']:
   v=(p.parent/x['name']).read_bytes();assert len(v)==x['bytes'] and hashlib.sha256(v).hexdigest()==x['sha256'];chunks.append(v)
  b=lzma.decompress(b''.join(chunks));assert len(b)==m['bytes'] and hashlib.sha256(b).hexdigest()==m['sha256']
 manifest.append(dict(source=n,file=f,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b)));return pd.read_csv(io.BytesIO(b))
cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:j for j,d in enumerate(cal)};rows=[]
def add(W,res,co,arm,mode,base,alt,delta,dd,sc,src,date='date'):
 for z in W.to_dict('records'):
  if bool(z.get('valid',True)) is False or bool(z.get('settled',True)) is False:continue
  v=float(z[alt]);b=float(z[base]);de=float(z[delta]) if delta else v-b;assert abs(v-b-de)<1e-8,(src,z[date],v,b,de)
  rows.append(dict(res=res,period=co(z) if callable(co) else co,date=z[date],mode=mode(z) if callable(mode) else mode,capital=int(z['capital']),scenario=z[sc],candidate=arm(z) if callable(arm) else arm,base=b,ret=v,delta=de,dd_delta=float(z[dd]) if dd else np.nan,source=src))
# Exact fixed episode source, only original stock pool.
n='dot_breadth_budget_multisource_evidence_20270102';A=read(n,'paired_clean.csv');A=A[A.group=='original']
for per,res,co in [('old_exact_1m','1m','old'),('late_exact_1m_broad','1m','late'),('old_5m_calibration','5m','old'),('late_true_5m','5m','late')]:
 W=A[A.period==per];add(W,res,co,lambda z:'budget_'+z['policy'],'dip','base','candidate','delta','dd_delta','scenario',n)
n='dot_size_cohort_breadth_paired_evidence_20270102';A=read(n,'paired.csv');A=A[(A.group=='original')&A.policy.isin(['both','either'])]
for per,res,co in [('old_exact_1m','1m','old'),('late_exact_1m_broad','1m','late'),('old_5m_calibration','5m','old'),('late_true_5m','5m','late')]:add(A[A.period==per],res,co,lambda z:'size_'+z['policy'],'dip','base','net','delta','dd_delta','scenario',n)
n='dot_narrow_budget_minimum_seat_gate_20270102';A=read(n,'paired.csv');A=A[A.group=='original']
for per,res,co in [('old_exact_1m','1m','old'),('late_exact_1m_broad','1m','late'),('old_5m_calibration','5m','old'),('late_true_5m','5m','late')]:add(A[A.period==per],res,co,'seat_min3','dip','base','candidate','delta_base','dd_delta','scenario',n)
n='dot_pulse_intraday_overnight_verified_actions_20270102';A=read(n,'paired_aggregate.csv');A=A[A.group=='original'];add(A,'1m','old',lambda z:'rank_'+z['variant'],'dip','base','candidate','delta','dd_delta','pressure',n,date='start')
n='dot_true_5m_dip_partial_exit_20270102';A=read(n,'paired.csv');A=A[A.group=='original'].copy();A['dd_delta']=A.candidate_dd-A.base_dd
for per in ['old','late']:add(A[A.period==per],'5m',per,lambda z:'exit_'+z['policy'],'dip','base','candidate','delta','dd_delta','scenario',n)
n='dot_native_pulse_integer_etf_control_20270102';A=read(n,'reset_paired.csv');A=A.copy();A['period']=A.cohort.map({'old_exact':'old','late_5m':'late','2020_extra':'2020'});add(A,'5m',lambda z:z['period'],lambda z:'etf_'+z['arm'],lambda z:z['mode'],'native_ret','ret','delta','dd_delta','scenario',n)
# Cash diagnostic, not part of candidate FWER family.
Z=pd.DataFrame(rows);assert not Z.duplicated(['res','period','date','mode','capital','scenario','candidate']).any();Z.to_csv(O/'standardized_pairs.csv',index=False);pd.DataFrame(manifest).to_csv(O/'source_manifest.csv',index=False)
# Same-date baseline variability, critical for not silently mixing execution experiments.
B=Z.groupby(['res','period','date','mode','capital','scenario']).base.agg(['min','max','size']).reset_index();B['spread']=B['max']-B['min'];B.to_csv(O/'baseline_consistency.csv',index=False)
# Family: same resolution, mode, period, complete exact date intersection. The late 1m dip broad is a single independent event; 5m old/late select common 15 arms only.
tests=[];summ=[];choices=[];checks=[];sel_summary=[];max_family=[]
def signflip(X,dates,key,settings):
 X=np.asarray(X,float);n,p=X.shape;mean=X.mean(0);blocks=np.array([di[d]//60 for d in dates]);u=np.array([(X[blocks==b]-mean).sum(0) for b in np.unique(blocks)]);nb=len(u)
 if nb<5:return
 se=np.sqrt(nb/(nb-1)*np.sum(u*u,axis=0))/n;nonzero=se>1e-10;obs=np.divide(mean,se,out=np.zeros(p),where=nonzero);rng=np.random.default_rng(20270102)
 signs=np.array(list(itertools.product([-1.,1.],repeat=nb))) if nb<=16 else rng.choice([-1.,1.],size=(50000,nb));T=(signs@u)/n;T=np.divide(T,se,out=np.zeros_like(T),where=nonzero);mx=T.max(1);mabs=np.abs(T).max(1);q=float(np.quantile(mabs,.95));pbest=float((1+np.count_nonzero(mx>=max(obs)))/(1+len(mx)))
 max_family.append(dict(**key,settings=settings,dates=n,candidates=p,blocks=nb,sign_patterns=len(signs),best_observed_t=max(obs),best_adjusted_p=pbest,simultaneous_critical=q))
 for j,c in enumerate(key['arms'].split('|')):
  tests.append(dict(res=key['res'],mode=key['mode'],period=key['period'],settings=settings,candidate=c,dates=n,blocks=nb,mean=mean[j],cluster_se=se[j],t=obs[j],p_one=(1+np.count_nonzero(T[:,j]>=obs[j]))/(len(T)+1),p_fwer=(1+np.count_nonzero(mx>=obs[j]))/(len(T)+1),sim_lo=mean[j]-q*se[j],sim_hi=mean[j]+q*se[j],drop_best3=np.sort(X[:,j])[:-3].mean(),positive=(X[:,j]>0).sum()))
def make_panel(W,arms):
 V=W[W.candidate.isin(arms)].pivot(index=['date','capital','scenario'],columns='candidate',values='delta').reindex(columns=arms).dropna();dates=sorted(set(V.index.get_level_values('date')));capsc=sorted(set(zip(V.index.get_level_values('capital'),V.index.get_level_values('scenario'))));dates=[dt for dt in dates if V.loc[dt].shape[0]==len(capsc)];V=V.loc[dates];return V,dates,capsc
for res,mode in [('1m','dip'),('5m','dip'),('5m','jump')]:
 allv=Z[(Z.res==res)&(Z['mode']==mode)];old=allv[allv.period=='old'];arms=sorted(old.candidate.unique());W,dates,settings=make_panel(old,arms);assert len(settings)==4
 # All alternatives complete old19 (dip) or old22 (jump ETF).
 checks.append(dict(res=res,mode=mode,period='old',candidates=len(arms),dates=len(dates),settings=len(settings),max_baseline_spread=float(B[(B.res==res)&(B['mode']==mode)&(B.period=='old')].spread.max())))
 for period in ['old','late','2020']:
  U=allv[allv.period==period]
  if U.empty:continue
  common=sorted(set(arms)&set(U.candidate));V,dd,st=make_panel(U,common)
  if not dd:continue
  for (cap,sc),T in V.groupby(level=['capital','scenario']):
   t=T.droplevel(['capital','scenario']);key=dict(res=res,mode=mode,period=period,arms='|'.join(common))
   for j,a in enumerate(common):
    q=t[a].to_numpy();ss=U[(U.candidate==a)&(U.capital==cap)&(U.scenario==sc)&U.date.isin(dd)];summ.append(dict(res=res,mode=mode,period=period,settings=f'{cap}_{sc}',candidate=a,dates=len(dd),mean=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,positive=(q>0).sum(),dd_delta=ss.dd_delta.mean()))
   signflip(t.to_numpy(),t.index.tolist(),key,f'{cap}_{sc}')
  T=V.groupby(level='date').mean();key=dict(res=res,mode=mode,period=period,arms='|'.join(common))
  for a in common:
   q=T[a].to_numpy();s0=V[a].groupby(level=['capital','scenario']).mean();summ.append(dict(res=res,mode=mode,period=period,settings='equal_four',candidate=a,dates=len(dd),mean=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,positive=(q>0).sum(),dd_delta=U[U.candidate.eq(a)&U.date.isin(dd)].dd_delta.mean(),worst_setting_mean=s0.min(),best_setting_mean=s0.max()))
  signflip(T.to_numpy(),T.index.tolist(),key,'equal_four')
 # Prequential only old common arms; do not combine 1m/5m dates. Late can evaluate candidate only if present; 2020 not used to pick.
 full=allv[allv.period.isin(['old','late'])];V,dd,settings=make_panel(full,arms)
 # 1m late rank arms absent -> only old complete; dynamically test incomplete candidate as unknown, not zero.
 if not dd:continue
 h=12 if mode=='dip' else 3
 for d0 in dd:
  ready=[d for d in dd if di[d]+h+5<di[d0]]
  choice='baseline';score=0.;trim=0.;raw_choice='baseline'
  if len(ready)>=8:
   fit=V.loc[ready];m=fit.groupby(level=['capital','scenario']).mean();worst=m.min(0);raw_choice=worst.idxmax();score=float(worst[raw_choice]);tt=[]
   for _,T in fit.groupby(level=['capital','scenario']):tt.append(np.sort(T[raw_choice].to_numpy())[:-3].mean())
   trim=float(np.min(tt))
   if score>0 and trim>0:choice=raw_choice
  for (cap,sc),T in V.loc[d0].groupby(level=['capital','scenario']):
   value=float(T[choice].iloc[0]) if choice!='baseline' else 0.;blind=float(T[raw_choice].iloc[0]) if raw_choice!='baseline' else 0.;choices.append(dict(res=res,mode=mode,date=d0,period='late' if d0>'2026-08-06' else 'old',capital=cap,scenario=sc,train_dates=len(ready),candidate=choice,raw_candidate=raw_choice,train_worst=score,train_trim=trim,delta=value,raw_delta=blind))
 q=pd.DataFrame([x for x in choices if x['res']==res and x['mode']==mode])
 for (cap,sc),T in q.groupby(['capital','scenario']):sel_summary.append(dict(res=res,mode=mode,capital=cap,scenario=sc,dates=len(T),traded_candidates=int((T.candidate!='baseline').sum()),mean=T.delta.mean(),untrimmed_selection_mean=T.raw_delta.mean(),late_dates=int((T.period=='late').sum()),late_mean=T.loc[T.period=='late','delta'].mean()))
pd.DataFrame(summ).to_csv(O/'candidate_summary.csv',index=False);pd.DataFrame(tests).to_csv(O/'max_t_tests.csv',index=False);pd.DataFrame(max_family).drop(columns=['arms']).to_csv(O/'family_statistics.csv',index=False);pd.DataFrame(checks).to_csv(O/'panel_checks.csv',index=False);pd.DataFrame(choices).to_csv(O/'prequential_choices.csv',index=False);pd.DataFrame(sel_summary).to_csv(O/'prequential_summary.csv',index=False)
T=pd.DataFrame(tests);U=pd.DataFrame(summ);(O/'result.json').write_text(json.dumps(dict(paired_rows=len(Z),sources=len(manifest),family_panels=len(max_family),tests=len(T),min_adjusted_p=float(T.p_fwer.min()),simultaneous_positive=int((T.sim_lo>0).sum()),max_baseline_spread=float(B.spread.max()),prequential_rows=len(choices)),indent=2));print(pd.DataFrame(checks).to_string(index=False));print(pd.DataFrame(max_family).query("settings=='equal_four'")[['res','mode','period','dates','candidates','blocks','best_adjusted_p']].round(4).to_string(index=False));print(T.query("settings=='equal_four' and period=='old'").sort_values(['res','mode','p_fwer'])[['res','mode','candidate','mean','drop_best3','p_fwer','sim_lo','sim_hi']].round(5).to_string(index=False));print(pd.DataFrame(sel_summary).round(5).to_string(index=False),flush=True)

