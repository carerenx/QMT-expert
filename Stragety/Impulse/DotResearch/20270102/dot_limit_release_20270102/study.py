from pathlib import Path
import numpy as np,pandas as pd,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_limit_pressure_20270102';O=R/'dot_limit_release_20270102';O.mkdir(exist_ok=True)
s=(SRC/'study.py').read_text(encoding='utf8').split("market_daily=etf.adj.pct_change()")[0]
exec(compile(s,'verified_limit_reader','exec'),globals());O=R/'dot_limit_release_20270102';SRC=R/'dot_limit_pressure_20270102'
S=pd.read_csv(SRC/'states.csv');events=[];state_rows=[]
for g,X in S.groupby('group'):
 X=X.sort_values('j');prev='none';prevj=-100;age=0;locks={};target=G==g
 for row in X.itertuples():
  j=row.j;st=row.state
  if j!=prevj+1:prev='none';age=0
  mode=None;phase=None;prior_age=age
  if st in ['up','down']:
   if st==prev:age+=1
   else:age=1
   mode=st;phase='onset' if age==1 else 'persistent'
  elif st=='none' and prev in ['up','down']:
   mode=prev;phase='release_single' if age==1 else 'release_persistent';age=0
  else:age=0
  prev=st;prevj=j
  if mode is None:continue
  state_rows.append(dict(group=g,date=row.date,j=j,mode=mode,phase=phase,prior_age=prior_age,age=age,up_rate=row.up_rate,down_rate=row.down_rate))
  ix=np.flatnonzero(eligible[j]&target)
  if len(ix)<20:continue
  sign=1 if mode=='up' else -1;hit=up if mode=='up' else dn
  # Prior sealed stocks now reopened, irrespective of today's absolute performance.
  recenthit=hit[j-1];todayhit=hit[j];rank=sign*(pr[j]-1)/limit[j]
  reopened=sorted(ix[recenthit[ix]&~todayhit[ix]],key=lambda k:(-rank[k],C[k]))[:5]
  other=sorted(ix[~recenthit[ix]&~todayhit[ix]&(rank[ix]>0)],key=lambda k:(-rank[k],C[k]))[:5]
  for h in [1,3]:
   key=(mode,phase,h)
   if j<locks.get(key,-1):continue
   locks[key]=j+h+2
   rt,fl,se=labels[h];ee=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   for arm,pick,div in [('whole',ix,len(ix)),('reopened5',reopened,5),('other5',other,5)]:
    a=np.array(pick,dtype=int);v=rt[j,a].sum()/div
    events.append(dict(group=g,date=row.date,mode=mode,phase=phase,h=h,arm=arm,selected=len(a),planned=div,filled=int(fl[j,a].sum()),settled=int(se[j,a].sum()),net=v,etf=ee,alpha=v-ee))
P=pd.DataFrame(events);P.to_csv(O/'events.csv',index=False);pd.DataFrame(state_rows).to_csv(O/'states.csv',index=False)
out=[]
for (mode,phase,h,arm),W in P.groupby(['mode','phase','h','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','alpha','etf']].mean()
   out.append(dict(mode=mode,phase=phase,h=h,arm=arm,period=per,group=g,n=len(Z),dates=len(Q),net=Q.net.mean(),etf=Q.etf.mean(),alpha=Q.alpha.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan,selected=int(Z.selected.sum()),planned=int(Z.planned.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
A=pd.DataFrame(out);A.to_csv(O/'summary.csv',index=False);print(A.query("group=='ALL' and h==3 and phase in ['release_single','release_persistent']").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(states=len(state_rows),events=len(P),stocks=len(C))),encoding='utf8')
