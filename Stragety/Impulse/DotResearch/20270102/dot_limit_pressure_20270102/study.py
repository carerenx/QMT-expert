from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';O=R/'dot_limit_pressure_20270102';O.mkdir(exist_ok=True)
# Read the validated full daily source, not proprietary raw returns from any external account.
s=(SRC/'study.py').read_text(encoding='utf8').split('# Precompute prospective exit labels')[0]
exec(compile(s,'verified_wide_daily','exec'),globals());O=R/'dot_limit_pressure_20270102'
# At close, near-limit proxy on known ordinary board structure, not a certified exchange quote.
pr=np.divide(rawclose,pre,out=np.full_like(rawclose,np.nan),where=(pre>0))
up=ok&known&(pr>=1+limit-.01)&(rawclose>=np.round(pre*(1+limit),2)-.01)
dn=ok&known&(pr<=1-limit+.01)&(rawclose<=np.round(pre*(1-limit),2)+.01)
den=ok&known&np.isfinite(pr)&(pre>0)
labels={}
for h in [1,3]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(130,len(d)-h-6):
  entry=j+1;v=buy[entry];filled[j]=v;price=ho[entry];out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   take=v&np.isnan(out)&sell[k];out[take]=ho[k,take];settled[j,take]=True
  miss=v&~settled[j]
  if miss.any():
   marks=np.full(len(C),np.nan)
   for k in range(entry+h+5,entry-1,-1):
    z=miss&np.isnan(marks)&np.isfinite(hc[k]);marks[z]=hc[k,z]
   out[miss]=marks[miss]
  r=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=r[v]-.006
 labels[h]=(ret,filled,settled)
market_daily=etf.adj.pct_change();states=[];events=[]
for g in range(5):
 peer=G!=g;target=G==g;den0=den[:,peer].sum(1);ur=up[:,peer].sum(1)/np.maximum(1,den0);dr=dn[:,peer].sum(1)/np.maximum(1,den0)
 u90=pd.Series(ur).rolling(120,min_periods=120).quantile(.9).shift(1).to_numpy();d90=pd.Series(dr).rolling(120,min_periods=120).quantile(.9).shift(1).to_numpy()
 prev='none';lock={}
 for j in range(130,len(d)-10):
  if d[j]<pd.Timestamp('2021-01-01') or den0[j]<1000:continue
  us=(ur[j]>=.01 and ur[j]>=u90[j]);ds=(dr[j]>=.01 and dr[j]>=d90[j]);st='both' if us and ds else 'up' if us else 'down' if ds else 'none';fresh=st!=prev;prev=st
  states.append(dict(group=g,date=str(d[j].date()),j=j,state=st,up_rate=ur[j],down_rate=dr[j],up_threshold=u90[j],down_threshold=d90[j],n_peer=int(den0[j]),fresh=fresh))
  # Direction-matched non-event controls on fixed calendar dates (not all days selected retrospectively).
  if st=='none' and j%13==0:
   st='control_up' if market_daily.iloc[j]>0 else 'control_down' if market_daily.iloc[j]<0 else 'none';fresh=True
  if st in ['both','none'] or not fresh:continue
  upper=st.endswith('up');ix=np.flatnonzero(eligible[j]&target);hit=(up[j] if upper else dn[j]);sign=1 if upper else -1
  if len(ix)<20:continue
  rank=sign*(pr[j]-1)/limit[j]
  hits=sorted(ix[hit[ix]],key=lambda k:(-rank[k],C[k]))[:5];open_candidates=ix[~hit[ix]&(rank[ix]>0)]
  near=sorted(open_candidates,key=lambda k:(-rank[k],C[k]))[:5]
  for h in [3,1]:
   if j<lock.get((st,h),-1):continue
   lock[(st,h)]=j+h+2;rt,fl,se=labels[h];ee=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   for arm,select,div in [('whole_proxy',ix,len(ix)),('limit_hit5',hits,5),('non_hit5',near,5)]:
    a=np.array(select,dtype=int);value=rt[j,a].sum()/div
    events.append(dict(group=g,date=str(d[j].date()),state=st,h=h,arm=arm,planned=div,selected=len(a),filled=int(fl[j,a].sum()),settled=int(se[j,a].sum()),net=value,etf=ee,alpha=value-ee,up_rate=ur[j],down_rate=dr[j]))
A=pd.DataFrame(events);A.to_csv(O/'events.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (st,h,arm),W in A.groupby(['state','h','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','alpha','etf']].mean()
   out.append(dict(state=st,h=h,arm=arm,period=per,group=g,n=len(Z),dates=len(Q),net=Q.net.mean(),alpha=Q.alpha.mean(),etf=Q.etf.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan,planned=int(Z.planned.sum()),selected=int(Z.selected.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("group=='ALL' and h==3").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print('events',len(A),'states',len(states),flush=True)
(O/'result.json').write_text(json.dumps(dict(stocks=len(C),states=len(states),events=len(A))),encoding='utf8')
