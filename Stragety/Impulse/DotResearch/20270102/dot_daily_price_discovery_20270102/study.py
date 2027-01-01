from pathlib import Path
import numpy as np,pandas as pd,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_limit_pressure_20270102';O=R/'dot_daily_price_discovery_20270102';O.mkdir(exist_ok=True)
s=(SRC/'study.py').read_text(encoding='utf8').split("market_daily=etf.adj.pct_change()")[0]
exec(compile(s,'verified_wide_daily','exec'),globals());O=R/'dot_daily_price_discovery_20270102'
prev=np.r_[np.full((1,len(C)),np.nan),hc[:-1]]
gap=np.divide(ho,prev,out=np.full_like(ho,np.nan),where=np.isfinite(prev)&(prev>0))-1
intra=np.divide(hc,ho,out=np.full_like(hc,np.nan),where=np.isfinite(ho)&(ho>0))-1
state_rows=[];events=[]
pressure=pd.read_csv(R/'dot_limit_pressure_20270102'/'states.csv').set_index(['group','date']).state
for g in range(5):
 peer=G!=g;target=G==g;lock={};prevstate='none'
 for j in range(130,len(d)-10):
  if d[j]<pd.Timestamp('2021-01-01'):continue
  q=eligible[j];peerq=q&peer&np.isfinite(gap[j])&np.isfinite(intra[j]);t=q&target&np.isfinite(intra[j]);ix=np.flatnonzero(t)
  if peerq.sum()<300 or len(ix)<20:continue
  gp=float(np.median(gap[j,peerq]));it=float(np.median(intra[j,peerq]));b=float((intra[j,peerq]>0).mean())
  if gp<=-.005 and it>=.003 and b>=.60:st='gap_down_repair'
  elif gp>=.005 and it<=-.003 and b<=.40:st='gap_up_fade'
  elif abs(gp)<.005 and it<=-.01 and b<=.40:st='intraday_selloff'
  elif abs(gp)<.005 and it>=.01 and b>=.60:st='intraday_rally'
  else:st='none'
  fresh=st!=prevstate;prevstate=st;date=str(d[j].date());pr=pressure.get((g,date),'unknown')
  state_rows.append(dict(group=g,date=date,j=j,state=st,fresh=fresh,gap=gp,intra=it,breadth=b,pressure=pr))
  if st=='none' and j%13==0:
   st='control_up' if it>0 else 'control_down';fresh=True
  if st=='none' or not fresh:continue
  score=intra[j]/np.maximum(vol[j],1e-9);ranks=sorted(ix,key=lambda k:(-score[k],C[k]));high=np.array(ranks[:5]);low=np.array(ranks[-5:])
  for h in [1,3]:
   if j<lock.get((st,h),-1):continue
   lock[(st,h)]=j+h+2
   rt,fl,se=labels[h];ee=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   for arm,pick in [('high',high),('low',low),('whole',ix)]:
    val=float(rt[j,pick].mean())
    events.append(dict(group=g,date=date,j=j,state=st,h=h,arm=arm,net=val,etf=ee,alpha=val-ee,pressure=pr,planned=len(pick),filled=int(fl[j,pick].sum()),settled=int(se[j,pick].sum())))
A=pd.DataFrame(events);A.to_csv(O/'events.csv',index=False);pd.DataFrame(state_rows).to_csv(O/'states.csv',index=False);out=[]
for (st,h,arm),W in A.groupby(['state','h','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','alpha']].mean()
   out.append(dict(state=st,h=h,arm=arm,period=per,group=g,n=len(Z),dates=len(Q),net=Q.net.mean(),etf=Q.etf.mean(),alpha=Q.alpha.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan,planned=int(Z.planned.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
# Direct same-date intra high/low contrast, date-block bootstrap (20 trading days, 5000)
contr=[]
for (st,h),W in A.groupby(['state','h']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  if V.empty:continue
  Q=V.pivot(index=['group','date','j'],columns='arm',values='net').dropna();Q['delta']=Q['high']-Q['low'];X=Q.reset_index().groupby(['j','date']).delta.mean().reset_index();a=X.groupby(X.j//20).delta.agg(['sum','count']).values
  if len(a):rng=np.random.default_rng(876+h);ix=rng.integers(0,len(a),(5000,len(a)));v=a[ix].sum(1);z=v[:,0]/v[:,1];lo,hi=np.quantile(z,[.025,.975])
  else:lo=hi=np.nan
  contr.append(dict(state=st,h=h,period=per,dates=len(X),delta=X.delta.mean(),lo=lo,hi=hi,trim3=np.sort(X.delta)[:-3].mean() if len(X)>3 else np.nan))
pd.DataFrame(contr).to_csv(O/'contrast.csv',index=False);print(S.query("group=='ALL' and h==3 and state not in ['control_up','control_down']").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(contr).query("h==3").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(stocks=len(C),states=len(state_rows),events=len(A))),encoding='utf8')
