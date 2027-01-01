from pathlib import Path
import sys,json,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_risk_budget_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date)
p=pq.ParquetFile(R/'v64/data/510300.pq').read(columns=['close']).to_pandas().close.to_numpy().reshape(-1,241);a=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str});ca=np.zeros(len(days));sp=np.ones(len(days))
for x in a[a.code=='510300'].itertuples():j=days.get_loc(x.date);ca[j]=x.cash;sp[j]=x.split
ref=(np.r_[p[0,-1],p[:-1,-1]]-ca)/sp;ratio=p[:,-1]/ref
sig=pd.Series(np.log(ratio),index=days.strftime('%Y-%m-%d')).rolling(20).std().shift(1);s0=sig.loc[:'2020-12-31'].median()
S=pd.read_csv(R/'dot_pulse_origin_20270102'/'strict_original.csv');assert len(S)==41 and (S.qualified==1).all()
P=pd.read_csv(R/'dot_pulse_origin_20270102'/'proxy_paths.csv')
# untouched identical event returns, fractional ideal account budget: actual new lots are not simulated.
paths=[]
for scope,Q in [('strict',S.assign(group='original',net=S.pct/100))]+list(P.groupby('scope')):
 for g,Z in Q.groupby('group'):
  for r in Z.itertuples():
   sigma=sig.loc[r.date];h=12 if r.mode=='dip' else 3
   for pol,w in [('fixed',1.),('vol',min(1,s0/sigma)),('horizon',min(1,s0/sigma*np.sqrt(3/h)))]:
    paths.append(dict(scope=scope,group=g,date=r.date,mode=r.mode,policy=pol,h=h,sigma=sigma,weight=w,base=r.net,net=w*r.net))
X=pd.DataFrame(paths)
for k,Z in X.groupby(['scope','group','policy','mode',X.date.str[:4]]):
 X.loc[Z.index,'matched']=Z.weight.mean()*Z.base
X.to_csv(O/'paths.csv',index=False)
out=[]
for (scope,policy),Z in X.groupby(['scope','policy']):
 for mode,W in [('all',Z)]+list(Z.groupby('mode')):
  for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
   for g,T in [('ALL',V)]+list(V.groupby('group')):
    if T.empty:continue
    Q=T.groupby('date')[['weight','net','base','matched']].mean().sort_index();r=Q.net.to_numpy();equity=np.r_[1,np.cumprod(1+r)];m=np.r_[1,np.cumprod(1+Q.matched)];b=np.r_[1,np.cumprod(1+Q.base)]
    out.append(dict(scope=scope,policy=policy,mode=mode,period=per,group=g,n=len(Q),weight=Q.weight.mean(),mean=Q.net.mean(),base=Q.base.mean(),matched=Q.matched.mean(),vs_matched=(Q.net-Q.matched).mean(),trim3=np.sort(Q.net-Q.matched)[:-3].mean() if len(Q)>3 else np.nan,comp=equity[-1]-1,dd=(equity/np.maximum.accumulate(equity)-1).min(),matched_dd=(m/np.maximum.accumulate(m)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),sd=r.std(ddof=1) if len(r)>1 else np.nan))
A=pd.DataFrame(out);A.to_csv(O/'summary.csv',index=False);print(A.query("group=='ALL' and mode=='all'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(A.query("group=='ALL' and scope=='strict' and mode!='all' and period=='all'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(sigma0=float(s0),strict_dates=len(S),proxy_paths=len(P),paths=len(X))),encoding='utf8')
