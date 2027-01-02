from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_daily_state_uncertainty_ensemble_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_liquidity_absorption_state_20270102/paths_aggregate.csv';M=pd.read_csv(P);M=M[M.cost=='pressure'].copy();M['dt']=pd.to_datetime(M.date);M['avail']=pd.to_datetime(M.exit);M=M.sort_values(['h','clock','date','group']);assert not M.duplicated(['h','clock','date','group']).any()
arms=['absorb','reversal_matched','accum_mom','momentum','accum_low','lowvol','pressure','reversal','highvol','etf','cash'];stock=arms[:-2]
protocol=dict(scope='real full-market actual daily close/next open pressure cost paths generated before this decision rule (report246). No optimization; annual or latest label only. Fixed clocks and fresh independent. Select/ensemble strategies based on previous fully matured outcomes from OTHER stock groups, date-level aggregation, 3-year trailing window, minimum 20 distinct dates, each chronological half >=10; train before current decision. No duplicate group pseudo independent sample.',weight='absolute positive evidence: min chronological half means and mean -1.28 HAC standard error >0. Stock also needs both half means excess vs ETF and mean-1.28 HAC positive. Candidate state score shrunk toward unconditional by 20 equivalent dates; soft = equal weight among all passing arms, hard = max score. Abstain cash if none. Compare state-blind soft/hard, equal diversification with matched exposure and same-state fixed; no leverage, no inferred actual integer execution.',evaluation='2022 onwards, dates after Aug6 separate, date-level averages and 60 trading-day cluster confidence, no overlap compounding unless exits before next entry. Source same pressure 1% stock/0.4% ETF costs; all shadow sleeves share date, not treated independent.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));rows=[];aud=[]
def hac(z,h):
 n=len(z);u=z-z.mean();L=min(n-1,3);v=np.dot(u,u)/n
 for k in range(1,L+1):v+=2*(1-k/(L+1))*np.dot(u[k:],u[:-k])/n
 return np.sqrt(max(v,0)/n)
def evidence(a,h):
 n=len(a);mid=n//2
 return min(a[:mid].mean(),a[mid:].mean(),a.mean()-1.28*hac(a,h))
def choose(H,state,h):
 ALL=H.groupby('date')[arms].mean().sort_index();T=ALL if state is None else H[H.state==state].groupby('date')[arms].mean().sort_index();n=len(T)
 if n<20:return [],{},n
 scores={};checks={}
 for k in arms[:-1]:
  a=T[k].to_numpy();x=a-T.etf.to_numpy();ab=evidence(a,h);ex=evidence(x,h) if k!='etf' else ab
  z=(a.mean()*n+ALL[k].mean()*20)/(n+20);checks[k]=(ab,ex,z)
  if ab>0 and ex>0 and z>0:scores[k]=z
 return list(scores),checks,n
for (h,clock),W in M.groupby(['h','clock']):
 for date,Z in W.groupby('date'):
  now=pd.Timestamp(date)
  if now.year<2022:continue
  for z in Z.to_dict('records'):
   H=W[(W.group!=z['group'])&(W.avail<now)&(W.dt>=now-pd.DateOffset(years=3))];assert (H.avail<now).all()
   for mode,st in [('state',z['state']),('blind',None)]:
    opts,checks,n=choose(H,st,h)
    for k,(ab,ex,score) in checks.items():aud.append(dict(h=h,clock=clock,date=date,group=z['group'],state=z['state'],mode=mode,arm=k,n=n,absolute=ab,excess=ex,score=score,passes=k in opts,train_last=H.avail.max().date().isoformat() if len(H) else ''))
    for variant in ['soft','hard']:
     a=opts if variant=='soft' else [max(opts,key=lambda k:(checks[k][2],k))] if opts else []
     if not a:a=['cash']
     ret=float(np.mean([z[k] for k in a]));exp=float(np.mean([k!='cash' for k in a]))
     rows.append(dict(h=h,clock=clock,date=date,entry=z['entry'],exit=z['exit'],group=z['group'],state=z['state'],policy=mode+'_'+variant,arms=' '.join(a),n=n,net=ret,active=exp,matched_etf=z['etf']*exp,matched_diverse=float(np.mean([z[k] for k in stock]))*exp))
   arms_fixed=['policy','same_state_control','same_state_etf','etf','cash']
   for k in arms_fixed:
    exp=0. if k=='cash' or k in ['policy','same_state_control','same_state_etf'] and z['state'] in ['bear','acute'] else 1.
    rows.append(dict(h=h,clock=clock,date=date,entry=z['entry'],exit=z['exit'],group=z['group'],state=z['state'],policy=k,arms=k,n=0,net=z[k],active=exp,matched_etf=z['etf']*exp,matched_diverse=float(np.mean([z[k] for k in stock]))*exp))
 print('ensemble',h,clock,len(rows),flush=True)
F=pd.DataFrame(rows);F.to_csv(O/'choices.csv',index=False);pd.DataFrame(aud).to_csv(O/'audit.csv',index=False);B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');di={d:j for j,d in enumerate(B[B.excluded_group==-1].date)}
D=F.groupby(['h','clock','date','policy']).agg(net=('net','mean'),active=('active','mean'),matched_etf=('matched_etf','mean'),matched_diverse=('matched_diverse','mean'),entry=('entry','min'),exit=('exit','max')).reset_index();out=[];boots=[]
for (h,c),W in D.groupby(['h','clock']):
 X=W[['date','entry','exit']].drop_duplicates().sort_values('date');assert X.date.is_unique;selected=[];last=''
 for z in X.itertuples():
  if z.entry>last:selected.append(z.date);last=z.exit
 for scope,V in [('all_paths',W),('nonoverlap',W[W.date.isin(selected)])]:
  for per,Q in [('all',V),('early',V[V.date<'2024-01-01']),('recent',V[(V.date>='2024-01-01')&(V.date<='2026-08-06')]),('late',V[V.date>'2026-08-06'])]:
   if Q.empty:continue
   Y=Q.pivot(index='date',columns='policy',values='net')
   for pol,Z in Q.groupby('policy'):
    z=Z.net.to_numpy();a=z-Z.matched_etf.to_numpy();b=z-Z.matched_diverse.to_numpy();n=len(z);eq=np.r_[1,np.cumprod(1+z)];out.append(dict(h=h,clock=c,scope=scope,period=per,policy=pol,dates=n,active=Z.active.mean(),net=z.mean(),alpha_etf=a.mean(),alpha_diverse=b.mean(),trim3=np.sort(a)[:-3].mean() if n>3 else np.nan,compound=eq[-1]-1 if scope=='nonoverlap' else np.nan,dd=(eq/np.maximum.accumulate(eq)-1).min() if scope=='nonoverlap' else np.nan))
   for a,b in [('state_soft','blind_soft'),('state_hard','blind_hard'),('state_soft','same_state_etf')]:
    v=(Y[a]-Y[b]).rename('delta');j=np.array([di[d] for d in v.index]);T=v.groupby(j//60).agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(T),(5000,len(T)));t=T[ix].sum(1);r=t[:,0]/t[:,1];boots.append(dict(h=h,clock=c,scope=scope,period=per,comparison=a+'-'+b,dates=len(v),delta=v.mean(),trim3=np.sort(v)[:-3].mean() if len(v)>3 else np.nan,lo=np.quantile(r,.025) if len(T)>1 else np.nan,hi=np.quantile(r,.975) if len(T)>1 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(input_rows=len(M),eval_rows=len(F),date_count=F.date.nunique(),source_sha=hashlib.sha256(P.read_bytes()).hexdigest()),indent=2));print(S.query("period=='all' and scope=='nonoverlap' and policy in ['state_soft','blind_soft','state_hard','same_state_etf']").round(5).to_string(index=False),flush=True)

