from pathlib import Path
import numpy as np,pandas as pd,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_expansion_20270102'
s=(O/'study.py').read_text(encoding='utf8').split("rows=[];events=[];locks={}")[0]
exec(compile(s,'checked_etf_reader','exec'),globals())
E=pd.read_csv(O/'etf_events.csv',dtype={'codes':str});X=E[(E['mode']=='jump')&(E.state=='local')&(E.scope=='cash')]
rows=[]
for x in X.itertuples():
 d=pd.Timestamp(x.date)
 for c in x.codes.split():
  r=fund[c].loc[d];rows.append(dict(date=x.date,j=x.j,code=c,n=len(x.codes.split()),r=float(r.forward3),cap=bool(r.cap3)))
P=pd.DataFrame(rows);P.to_csv(O/'local_jump_constituents.csv',index=False)
out=[]
for per,V in [('early',P[P.date<'2024-01-01']),('recent',P[P.date>='2024-01-01']),('all',P)]:
 for excluded in ['none']+sorted(P.code.unique()):
  Q=V[V.code!=excluded];D=Q.groupby(['j','date']).r.mean().reset_index();D=D.merge(X[['date','r_base','r_other']],on='date',validate='one_to_one')
  if D.empty:continue
  D['net']=D.r-.002;D['alpha']=D.r-D.r_other;D['b']=D.j//20
  a=D.groupby('b').alpha.agg(['sum','count']).values;rng=np.random.default_rng(9102);ix=rng.integers(0,len(a),(10000,len(a)));z=a[ix].sum(1);boot=z[:,0]/z[:,1]
  out.append(dict(period=per,exclude=excluded,dates=len(D),net=D.net.mean(),alpha=D.alpha.mean(),lo=np.quantile(boot,.025),hi=np.quantile(boot,.975),net_pressure=(D.r-.004).mean(),trim3=np.sort(D.alpha)[:-3].mean() if len(D)>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'local_jump_leave_one.csv',index=False)
for per,V in [('early',P[P.date<'2024-01-01']),('recent',P[P.date>='2024-01-01']),('all',P)]:
 print(per,V.groupby('code').r.agg(['size','mean']).to_string(),flush=True)
print(S.to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
