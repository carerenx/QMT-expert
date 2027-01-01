from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_walkforward_policy_20270102'
p1=R/'dot_wide_factor_state_20270102'/'paths.csv';p2=R/'dot_industry_salience_20270102'/'paths.csv'
A=pd.read_csv(p1);B=pd.read_csv(p2);B=B[B.h==12]
core=['momentum','reversal','lowvol','etf'];peer=['low_winner','high_loser']
keys=['clock','group','date','state']
X=A[A.policy.isin(core)].pivot(index=keys,columns='policy',values='net').join(B[B.policy.isin(peer)].pivot(index=keys,columns='policy',values='net'),how='inner').dropna().reset_index()
assert not X.duplicated(['clock','group','date']).any();X.date=pd.to_datetime(X.date);X=X.sort_values(['clock','date','group'])
arms=core+peer
rows=[];audit=[]
for clock,W in X.groupby('clock'):
 for j,L in W.groupby('date'):
  if j<pd.Timestamp('2024-01-01'):continue
  # Last training decision at least 30 calendar days before current: 12 session hold+5 sale retries
  # The exact stock-trading calendar is additionally built from known original wide state timestamps.
  unique=sorted(W.date.unique());pos=unique.index(j)
  prevdates=unique[:max(0,pos-1)] # 13-day clock: exclude immediately previous signal; 26 trading-day separation
  stop=j-pd.Timedelta(days=30);start=j-pd.DateOffset(years=3)
  for z in L.itertuples():
   H=W[(W.group!=z.group)&(W.state==z.state)&(W.date>=start)&(W.date<=stop)&(W.date.isin(prevdates))]
   # Previous dates aggregated before the statistical screen; group rows are not independent observations.
   T=H.groupby('date')[arms].mean()
   for gate in ['strict','mean']:
    options=[]
    for arm in arms:
     n=len(T)
     if n<12:continue
     r=T[arm];a=r-T.etf;mu=float(r.mean());alpha=float(a.mean());se=float(r.std(ddof=1)/np.sqrt(n));ase=float(a.std(ddof=1)/np.sqrt(n));mult=1.645 if gate=='strict' else 0.
     absbound=mu-mult*se;relbound=alpha-mult*ase
     score=absbound if arm=='etf' else min(absbound,relbound)
     if score>0:options.append((score,arm,n,mu,alpha))
     audit.append(dict(clock=clock,date=str(j.date()),group=z.group,state=z.state,gate=gate,arm=arm,dates=n,train_mu=mu,train_alpha=alpha,abs_bound=absbound,rel_bound=relbound,pass_gate=score>0))
    pick=max(options,key=lambda x:(x[0],x[1]))[1] if options else 'cash'
    net=float(getattr(z,pick)) if pick!='cash' else 0.;exp=pick!='cash'
    rows.append(dict(clock=clock,group=z.group,date=str(j.date()),state=z.state,policy='wf_'+gate,arm=pick,invested=exp,net=net,matched_etf=z.etf*exp,n_train=len(T)))
   for pol,arm in [('fixed_etf','etf' if z.state!='bear' else 'cash'),('fixed_lowvol','lowvol' if z.state!='bear' else 'cash'),('fixed_style','momentum' if z.state=='bull' else 'reversal' if z.state=='mixed' else 'cash'),('always_etf','etf'),('cash','cash')]:
    v=float(getattr(z,arm)) if arm!='cash' else 0.;rows.append(dict(clock=clock,group=z.group,date=str(j.date()),state=z.state,policy=pol,arm=arm,invested=arm!='cash',net=v,matched_etf=z.etf*(arm!='cash'),n_train=0))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(audit).to_csv(O/'selection_audit.csv',index=False)
out=[]
for (clock,policy),W in P.groupby(['clock','policy']):
 for period,V in [('recent',W[W.date<='2026-08-06']),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','matched_etf','invested']].mean().sort_index();a=Q.net-Q.matched_etf;eq=np.r_[1,np.cumprod(1+Q.net)]
   out.append(dict(clock=clock,policy=policy,period=period,group=g,dates=len(Q),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);P.groupby(['clock','policy','state','arm']).size().rename('count').reset_index().to_csv(O/'selection_counts.csv',index=False)
print(S.query("group=='ALL'")[['clock','policy','period','dates','invested','net','alpha','trim3','compound','dd']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(P.query("policy in ['wf_strict','wf_mean']").groupby(['clock','policy','arm']).size().to_string())
(O/'result.json').write_text(json.dumps(dict(rows=len(X),eval_rows=len(P),train_audits=len(audit),source_sha256={p.name+str(i):hashlib.sha256(p.read_bytes()).hexdigest() for i,p in enumerate([p1,p2])}),indent=2))
