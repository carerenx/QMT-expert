from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_regime_duration_2020_extra_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_regime_duration_2020_extra_20270102'
D=pd.DataFrame(hc);r20=D.pct_change(20,fill_method=None).to_numpy();er20=etf.adj.pct_change(20).to_numpy();r5=D.pct_change(5,fill_method=None).to_numpy();n=len(C)
# State from held-out group peers only. Persistent bear/bull means at least 10 consecutive trading dates, fresh transition to mixed/bull/bear observed close.
arts=[];events=[];stock=[]
for g in range(5):
 peer=G!=g;target=~peer;state=np.full(len(d),'unknown',dtype='U10');breadth=np.full(len(d),np.nan);streak=np.zeros(len(d),int);lock={k:-1 for k in ['long_bear_exit','short_bear_exit','long_bull_exit','short_bull_exit']}
 for j in range(40,len(d)-1):
  p=eligible[j]&peer&np.isfinite(r20[j])
  if p.sum()<300:continue
  b=(r20[j,p]>0).mean();breadth[j]=b;state[j]='bull' if er20[j]>0 and b>=.6 else 'bear' if er20[j]<0 and b<=.4 else 'mixed'
  streak[j]=streak[j-1]+1 if state[j]==state[j-1] else 1
  arts.append(dict(group=g,j=j,date=str(d[j].date()),state=state[j],breadth=b,run=streak[j],etf20=er20[j]))
  if d[j]>=pd.Timestamp('2021-01-01') or j>=len(d)-26 or state[j] in ['unknown',state[j-1]] or state[j-1] not in ['bull','bear']:continue
  side=state[j-1];kind=('long_' if streak[j-1]>=10 else 'short_')+side+'_exit'
  if j<lock[kind]:continue
  lock[kind]=j+21
  ix=np.flatnonzero(eligible[j]&target&np.isfinite(r20[j]))
  if len(ix)<100:continue
  # Pre-fixed volatility baskets 10 each (same ten liquidity buckets, to limit size/liquidity effects).
  order=np.array(sorted(ix,key=lambda k:(liq[j,k],C[k])));buckets=np.array_split(order,10);pick=lambda sign:np.array([sorted(a,key=lambda k:(sign*vol[j,k],C[k]))[0] for a in buckets]);A=dict(highvol=pick(-1),lowvol=pick(1),whole=ix)
  for h in [5,12,20]:
   # next open; actual valid open and up to 5 days to sell; not filled cash. explicit unresolved marks.
   e=j+1;v=buy[e];op=ho[e];out=np.full(n,np.nan);settled=np.zeros(n,bool)
   for k in range(e+h,e+h+6):
    z=v&np.isnan(out)&sell[k];out[z]=ho[k,z];settled[z]=True
   miss=v&~settled
   for k in range(e+h+5,e-1,-1):
    z=miss&np.isnan(out)&np.isfinite(hc[k]);out[z]=hc[k,z]
   rr=np.zeros(n);rr[v]=out[v]/op[v]-1-.006
   ef=float(etf.adj_open.iloc[e+h]/etf.adj_open.iloc[e]-1-.002)
   for pol,a in A.items():stock.append(dict(group=g,date=str(d[j].date()),state=kind,run=streak[j-1],h=h,policy=pol,net=float(np.nanmean(rr[a])),etf=ef,filled=int(v[a].sum()),settled=int(settled[a].sum()),n=len(a),breadth=b))
   events.append(dict(group=g,date=str(d[j].date()),state=kind,run=streak[j-1],h=h,etf=ef,breadth=b))
P=pd.DataFrame(stock);P.to_csv(O/'paths.csv',index=False);E=pd.DataFrame(events);E.to_csv(O/'events.csv',index=False);F=pd.DataFrame(arts);F.to_csv(O/'states.csv',index=False)
out=[]
for (st,h,pol),W in P.groupby(['state','h','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  if V.empty:continue
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   a=Z.groupby('date')[['net','etf']].mean();alpha=a.net-a.etf
   out.append(dict(state=st,h=h,policy=pol,period=per,group=g,dates=len(a),net=a.net.mean(),etf=a.etf.mean(),alpha=alpha.mean(),trim3=np.sort(alpha)[:-3].mean() if len(alpha)>3 else np.nan,etf_trim3=np.sort(a.etf)[:-3].mean() if len(a)>3 else np.nan,seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(F),events=len(E),paths=len(P),dates=int(E.date.nunique())),indent=2));print(S.query("group=='ALL' and period=='all'")[['state','h','policy','dates','net','etf','alpha','trim3','etf_trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

