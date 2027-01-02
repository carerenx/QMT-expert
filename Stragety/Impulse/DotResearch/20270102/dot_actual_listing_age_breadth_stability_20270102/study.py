from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_listing_age_breadth_stability_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='actual full daily source; report245 shows 1889 first known positive trade reference conflicts, predominantly IPO first day. Quantify breadth/market-state sensitivity if requiring 20/60 past observed traded sessions, or 20/60 uninterrupted known closes through flat suspension. First sample Jan2 is not necessarily IPO, warmup60. True current trade and nonST only; do not use future listing info. Compare actual native prior5 dates and late proxy dates, market state threshold flips. No change to native rules.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));A=np.load(U/'official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();close=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<1e-7);lr=np.where(good,np.log(close/ref),np.where(flat,0.,np.nan)).astype(np.float64);age=np.cumsum(good,axis=0,dtype=np.int16);known=np.isfinite(lr);j0=np.arange(len(D))[:,None];lastbad=np.maximum.accumulate(np.where(known,-1,j0),axis=0);cont=j0-lastbad;B=pd.read_csv(U/'daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].set_index('date').reindex(D);rows=[]
for h in [1,5,20]:
 T=pd.DataFrame(lr).rolling(h,min_periods=h).sum().to_numpy()
 for j in range(61,len(D)):
  q=good[j]&(st[j]==0)&np.isfinite(T[j])
  base=float((T[j,q]>0).mean());r0=B.iloc[j]['b'+str(h)];assert abs(base-r0)<.003
  for nm,M in [('age20',age[j-1]>=20),('age60',age[j-1]>=60),('cont20',cont[j-1]>=20),('cont60',cont[j-1]>=60)]:
   ok=q&M;a=float((T[j,ok]>0).mean());rows.append(dict(date=D[j],h=h,filter=nm,stocks_base=int(q.sum()),stocks=int(ok.sum()),base=base,source_breadth=r0,candidate=a,delta=a-base,excluded=int((q&~M).sum())))
P=pd.DataFrame(rows);P.to_csv(O/'daily.csv',index=False);out=[]
for (h,nm),W in P.groupby(['h','filter']):
 for per,Q in [('all',W),('late',W[W.date>'2026-08-06'])]:
  row=dict(h=h,filter=nm,period=per,days=len(Q),mean_excluded=Q.excluded.mean(),mae=Q.delta.abs().mean(),max_abs=Q.delta.abs().max(),p95=Q.delta.abs().quantile(.95))
  for th in [.2,.4,.6]:row['flip'+str(int(th*100))]=int(((Q.base<=th)!=(Q.candidate<=th)).sum())
  out.append(row)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);di={d:j for j,d in enumerate(D)};N=pd.read_csv(R/'dot_v193_breadth_extra_20270102/v193_breadth_map.csv');sig=list(N.day)+['2026-10-09','2026-10-27','2026-11-19'];sig=sorted(set(sig));events=[]
for d in sig:
 for z in P[(P.h==5)&(P.date==D[di[d]-1])].itertuples():
  events.append(dict(signal=d,prior=z.date,filter=z.filter,base=z.base,candidate=z.candidate,flip=(z.base<=.2)!=(z.candidate<=.2),stocks_excluded=z.excluded))
E=pd.DataFrame(events);E.to_csv(O/'native_events.csv',index=False);(O/'result.json').write_text(json.dumps(dict(rows=len(P),native_events=len(sig),flips=int(E.flip.sum()),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(S.round(5).to_string(index=False),flush=True);print(E[E.flip].to_string(index=False),flush=True)

