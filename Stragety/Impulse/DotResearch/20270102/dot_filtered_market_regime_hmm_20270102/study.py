from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_filtered_market_regime_hmm_20270102';O.mkdir(exist_ok=True)
protocol=dict(model='4-state diagonal Gaussian HMM, sticky transitions, fixed single deterministic initialization; each annual model trained only dates before that year; live filtering posterior (no future smoothing at test)',features='ETF510300 lag-free close20 log return, realized20 log vol, cross seven ETF 20d positive breadth, cross-index 20d dispersion. All known at market close; all seven ETFs require actual full lookback from listing; no missing return counted as negative. Minimum 150 training dates.',labels='high_vol assigned greatest fitted vol mean; among other states bull highest 20day return, bear lowest, range remaining. No semantic labels inferred from future returns.',strategy='next-open 510300 exposure bull=1 range=.5 bear=0 high_vol=.5 only if known 5day market return>0 else0; soft posterior-weighted arm and hard most probable state (uncertain max posterior<.6 => .5). Compare price trend and fixed historical train average risk, no leverage.',risk='actual future 5/20 trading sessions return and realized vol; date-clock and annual OOT; transaction .1% per side daily changes; proxy not executable lots')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
ns={};f=R/'dot_etf_new_time_20270102/study.py';exec(compile(f.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf_daily','exec'),ns);F=ns['F'];codes=sorted(F);d=F['510300'].index;P=pd.concat([F[c].adj.reindex(d).rename(c) for c in codes],axis=1);ret=np.log(P).diff();r20=np.log(P/P.shift(20));D=pd.DataFrame(index=d);D['r20']=r20['510300'];D['logvol']=np.log(ret['510300'].rolling(20).std()*np.sqrt(242));D['breadth']=(r20>0).mean(axis=1);D['dispersion']=r20.std(axis=1);D['r5']=P['510300'].pct_change(5);D['open']=F['510300'].adj_open;D['close']=P['510300'];D=D[np.isfinite(D[['r20','logvol','breadth','dispersion']].to_numpy()).all(1)&r20.notna().all(1)].copy(); assert P.loc[D.index].notna().all().all()
fields=['r20','logvol','breadth','dispersion'];K=4
def emission(X,m,v):
 z=X[:,None,:]-m[None,:,:];log=-.5*np.sum(z*z/v+np.log(2*np.pi*v),axis=2);shift=log.max(1);return np.exp(log-shift[:,None]),shift
def forward(e,A,pi):
 n=len(e);f=np.zeros((n,K));scale=np.zeros(n);w=pi*e[0];scale[0]=w.sum();f[0]=w/scale[0]
 for i in range(1,n):
  w=(f[i-1]@A)*e[i];scale[i]=w.sum();f[i]=w/scale[i]
 return f,scale
def fit(X):
 # Deterministic four prototypes selected from market feature quantiles, no future returns.
 r=X[:,0];v=X[:,1];rhi=np.quantile(r,.7);rlo=np.quantile(r,.3);vhi=np.quantile(v,.75);labels=np.select([v>=vhi,r>=rhi,r<=rlo],[0,1,2],3)
 m=np.stack([X[labels==k].mean(0) for k in range(K)]);V=np.stack([np.maximum(X[labels==k].var(0),.08) for k in range(K)]);A=np.full((K,K),.05/(K-1));np.fill_diagonal(A,.95);pi=np.ones(K)/K;ll=-np.inf
 for it in range(40):
  e,shift=emission(X,m,V);a,sc=forward(e,A,pi);b=np.ones_like(a)
  for i in range(len(X)-2,-1,-1):b[i]=A@(e[i+1]*b[i+1])/sc[i+1]
  g=a*b;g/=g.sum(1)[:,None];xi=np.einsum('ti,ij,tj->ij',a[:-1],A,(e[1:]*b[1:])/sc[1:,None]);A=xi+np.eye(K)*5.+.1;A/=A.sum(1)[:,None];pi=(g[0]+.1)/(g[0].sum()+.4);count=g.sum(0);m=(g.T@X)/count[:,None];V=np.maximum((g.T@(X**2))/count[:,None]-m*m,.05);new=float(np.log(sc).sum()+shift.sum())
  if abs(new-ll)<1e-5:break
  ll=new
 return m,V,A,pi,it+1,ll
def relabel(m):
 hi=int(np.argmax(m[:,1]));rest=[k for k in range(K) if k!=hi];bu=max(rest,key=lambda k:m[k,0]);be=min(rest,key=lambda k:m[k,0]);ra=next(k for k in rest if k not in [bu,be]);return {'high_vol':hi,'bull':bu,'bear':be,'range':ra}
rows=[];profiles=[]
for year in range(2022,2027):
 tr=D[D.index.year<year];te=D[D.index.year==year];
 if len(tr)<150:continue
 X=tr[fields].to_numpy();mu=X.mean(0);sd=X.std(0);X=(X-mu)/sd;m,V,A,pi,it,ll=fit(X);labels=relabel(m);e,_=emission(X,m,V);post,_=forward(e,A,pi);last=post[-1];wtrain=np.column_stack([np.where(tr.r5>0,.5,0.),np.ones(len(tr)),np.zeros(len(tr)),np.full(len(tr),.5)])
 weights=np.zeros_like(post)
 for j,k in enumerate(['high_vol','bull','bear','range']):weights[:,labels[k]]=wtrain[:,j]
 const=float(np.mean(np.sum(post*weights,axis=1)));Q=(te[fields].to_numpy()-mu)/sd;e,_=emission(Q,m,V);a,_=forward(e,A,last@A)
 for k,j in labels.items():profiles.append(dict(year=year,state=k,train=len(tr),iter=it,fit_ll=ll,mean_20d=float(m[j,0]*sd[0]+mu[0]),mean_vol=float(np.exp(m[j,1]*sd[1]+mu[1])),mean_breadth=float(m[j,2]*sd[2]+mu[2]),mean_dispersion=float(m[j,3]*sd[3]+mu[3]),train_share=float(post[:,j].mean()),persist=float(A[j,j]),prospective_constant=const))
 for idx,(dt,z) in enumerate(te.iterrows()):
  pr={k:float(a[idx,j]) for k,j in labels.items()};lab=max(pr,key=pr.get);mx=pr[lab];w={'high_vol':.5 if z.r5>0 else 0.,'bull':1.,'bear':0.,'range':.5}
  rows.append(dict(date=str(dt.date()),year=year,state=lab,confidence=mx,**{'p_'+k:v for k,v in pr.items()},soft=sum(pr[k]*w[k] for k in pr),hard=w[lab] if mx>=.6 else .5,price_trend=float(z.r20>0),constant=const,hold=1.))
M=pd.DataFrame(rows);M.to_csv(O/'filtered_daily.csv',index=False);pd.DataFrame(profiles).to_csv(O/'state_profiles.csv',index=False)
# Risk state and return are outcomes, calculated after states are frozen.
S=M.set_index(pd.to_datetime(M.date));S=S.join(D[['close','open']]);forwards=[]
for h in [5,20]:
 r0=ret['510300'].pow(2).rolling(h).mean().shift(-h)*242;ret0=D.open.shift(-(h+1))/D.open.shift(-1)-1
 for clock in [0,h//2]:
  V=S.iloc[clock::h].copy();V['future_vol']=np.sqrt(r0.reindex(V.index));V['future_ret']=ret0.reindex(V.index);V=V.dropna(subset=['future_vol','future_ret'])
  for per,W in [('all',V),('early',V[V.year<2024]),('recent',V[(V.year>=2024)&(V.date<='2026-08-06')]),('late',V[V.date>'2026-08-06'])]:
   for state,Z in W.groupby('state'):forwards.append(dict(h=h,clock=clock,period=per,state=state,dates=len(Z),future_vol=Z.future_vol.mean(),future_ret=Z.future_ret.mean(),tail10=np.sort(Z.future_ret)[:max(1,int(np.ceil(len(Z)*.1)))].mean(),mean_confidence=Z.confidence.mean()))
pd.DataFrame(forwards).to_csv(O/'state_outcomes.csv',index=False)
# Continuous daily actual next-open price proxy, position change with 0.1% per side and drift.
B=[];curves=[];rr=D.open.shift(-1)/D.open-1
for k in ['soft','hard','price_trend','constant','hold']:
 sig=S[k].shift(1);z=rr.reindex(S.index);w=0.;nav=1.;daily=[]
 for date,(target,r0) in pd.DataFrame({'target':sig,'ret':z}).iterrows():
  if not np.isfinite(target) or not np.isfinite(r0):continue
  prev=nav;chg=abs(w-target);nav*=1-.001*chg;w=target;gross=1+w*r0;nav*=gross;w=w*(1+r0)/gross;daily.append(dict(date=str(date.date()),policy=k,net=nav/prev-1,exposure=target,turn=chg))
 curves.extend(daily)
Q=pd.DataFrame(curves);Q.to_csv(O/'daily_policy_aggregate.csv',index=False)
for k,X in Q.groupby('policy'):
 for per,W in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]+[(str(y),X[X.date.str.startswith(str(y))]) for y in range(2022,2027)]:
  if W.empty:continue
  z=W.net.to_numpy();v=np.r_[1,np.cumprod(1+z)];B.append(dict(policy=k,period=per,days=len(W),annual=v[-1]**(252/len(z))-1,total=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min(),vol=np.std(z,ddof=1)*np.sqrt(252),exposure=W.exposure.mean(),turnover=W.turn.sum()))
T=pd.DataFrame(B);T.to_csv(O/'policy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(filtered_days=len(M),states=M.state.value_counts().to_dict(),uncertain=int((M.confidence<.6).sum()),protocol='annual forward filter only, 4 states no outcome optimization'),indent=2));print(pd.DataFrame(profiles).round(4).to_string(index=False));print(T[T.period.isin(['all','late'])].round(4).to_string(index=False),flush=True)

