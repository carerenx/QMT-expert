from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_market_synchronization_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';P=R/'dot_actual_daily_state_strategy_20270102'
protocol=dict(scope='true 2020–26 point-in-time all stocks daily return and real historical status. For each of five target groups, calculate exact average pairwise Pearson correlation over prior20 known daily returns of all other four groups; full same observations, no imputation except official flat suspension. Correlation rank thresholds fixed prior252 .25/.75 with 180 minimum. Test whether market synchronization (systemic vs rotation) predicts which already computed factor basket works; use both fixed daily clocks only, not old fresh paths chosen by different states.',candidate='bear: ETF20<0 and peer breadth20<=40% cash; systemic shock: ETF10<-4% and correlation≥prior75 percentile highvol; expansion: ETF20>0 and correlation high and peer breadth20≥50% momentum20; fragmentation: lower quartile correlation and ETF20>0 momentum20; remaining lowvol. Compare original six-state policy, same-state lowvol/ETF cash exposure, no hand-picking favorable date. 5/12/20 true daily open proxies already verified; no production change.',measure='average correlation = (sum of squared row sums of standardized stock returns/(h-1) minus N)/(N*(N-1)), exact identity checked on 20 sampled stocks. Current peer groups never include target names; quantile prior only.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=np.load(U/'official_daily_safe.npz');d=A['dates'].tolist();C=A['codes'].tolist();n=len(C);close=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<=1e-7);lr=np.where(good,np.log(np.maximum(close,1e-10)/np.maximum(ref,1e-10)),np.where(flat,0.,np.nan)).astype(float)
G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);B=pd.read_csv(U/'daily_breadth_aggregate.csv');B=B[B.excluded_group>=0].set_index(['date','excluded_group']);S=[]
def avg_corr(x):
 mu=x.mean(0);sd=x.std(0,ddof=1);mask=sd>1e-10;x=(x[:,mask]-mu[mask])/sd[mask];N=x.shape[1]
 if N<2:return np.nan,N
 v=(np.sum(x.sum(1)**2)/(x.shape[0]-1)-N)/(N*(N-1));return float(v),N
for j,date in enumerate(d):
 if j<19:continue
 x=lr[j-19:j+1];ok=np.isfinite(x).all(0)&good[j]&(st[j]==0)
 for g in range(5):
  ix=ok&(G!=g);v,N=avg_corr(x[:,ix]);assert N>=1000 and -.01<=v<=1.00001
  if j%250==0 and g==0:
   z=x[:,ix][:,:20];a,_=avg_corr(z);b=np.corrcoef(z,rowvar=False);assert abs(a-b[np.triu_indices(20,1)].mean())<1e-10
  st0=B.loc[(date,g)];S.append(dict(date=date,group=g,corr=v,stocks=N,b5=st0.b5,b20=st0.b20))
Q=pd.DataFrame(S);Q['lo']=Q.groupby('group')['corr'].transform(lambda x:x.shift(1).rolling(252,min_periods=180).quantile(.25));Q['hi']=Q.groupby('group')['corr'].transform(lambda x:x.shift(1).rolling(252,min_periods=180).quantile(.75));Q['sync']=np.where(Q['corr']>=Q.hi,'high',np.where(Q['corr']<=Q.lo,'low',np.where(Q.hi.notna(),'mid','warmup')))
S0=pd.read_csv(P/'states.csv')[['date','group','etf10','etf20']];Q=Q.merge(S0,on=['date','group'],how='left');Q['state']=np.where((Q.etf20<0)&(Q.b20<=.4),'bear',np.where((Q.etf10<-.04)&(Q.sync=='high'),'systemic_shock',np.where((Q.etf20>0)&(Q.sync=='high')&(Q.b20>=.5),'expansion',np.where((Q.etf20>0)&(Q.sync=='low'),'fragmentation','neutral'))))
# Shock overrides bear if both conditions, matching original acute priority.
Q.loc[(Q.etf10<-.04)&(Q.sync=='high'),'state']='systemic_shock';Q.to_csv(O/'states.csv',index=False)
P0=pd.read_csv(P/'paths_aggregate.csv');X=P0[P0.clock.str.startswith('fixed')].merge(Q[['date','group','sync','state','corr','stocks','lo','hi']],on=['date','group'],suffixes=('','_sync'));X=X[X.sync!='warmup'].copy()
X['rotation']=np.where(X.state_sync=='systemic_shock',X.highvol,np.where(X.state_sync.isin(['expansion','fragmentation']),X.momentum20,np.where(X.state_sync=='bear',0.,X.lowvol)))
X['same_state_lowvol_new']=np.where(X.state_sync=='bear',0.,X.lowvol);X['same_state_etf_new']=np.where(X.state_sync=='bear',0.,X.etf)
X.to_csv(O/'paired_paths.csv',index=False);out=[];boots=[]
for (h,c),T in X.groupby(['h','clock']):
 for pe,W in [('all',T),('early',T[T.date<'2024-01-01']),('recent',T[(T.date>='2024-01-01')&(T.date<='2026-08-06')]),('late',T[T.date>'2026-08-06'])]:
  for sta,Z in [('all',W)]+list(W.groupby('state_sync')):
   if Z.empty:continue
   V=Z.groupby('date')[['rotation','same_state_lowvol_new','same_state_etf_new','policy','highvol','momentum20','lowvol','etf']].mean();n0=len(V);v=V.rotation;delta=v-V.same_state_lowvol_new
   out.append(dict(h=h,clock=c,period=pe,state=sta,dates=n0,rotation=v.mean(),same_low=V.same_state_lowvol_new.mean(),same_etf=V.same_state_etf_new.mean(),original_policy=V.policy.mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n0>3 else np.nan,tail10=np.sort(v)[:max(1,int(np.ceil(n0*.1)))].mean(),highvol=V.highvol.mean(),momentum=V.momentum20.mean(),lowvol=V.lowvol.mean(),etf=V.etf.mean()))
   if sta=='all' and n0>=8:
    z=delta.to_numpy();rng=np.random.default_rng(20270102)
    for b in [3,5]:
     ix=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];r=z[ix].mean(1);boots.append(dict(h=h,clock=c,period=pe,dates=n0,block=b,alpha=z.mean(),lo=np.quantile(r,.025),hi=np.quantile(r,.975)))
A0=pd.DataFrame(out);A0.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(Q),usable_states=int((Q.sync!='warmup').sum()),paths=len(X),dates=X.date.nunique(),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest(),state_counts=Q[Q.sync!='warmup'].state.value_counts().to_dict()),indent=2));print(A0[(A0.period=='all')&(A0.state=='all')].round(4).to_string(index=False),flush=True);print(A0[(A0.period=='all')&(A0.state=='systemic_shock')].round(4).to_string(index=False),flush=True)

