from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_breadth_measurement_stability_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='actual full point-in-time 2020–26 daily source versus previous same-date local TDX daily universe and weekly-corrected reference; isolate reference error holding common eligible set constant, then historical universe and status coverage effects. 5/20-day positive breadth, thresholds .2/.4/.6, group-exclusion range and agreement. No returns or strategy adjustment from this audit.',method='trade today and real non-ST, valid history through gaps; actual return chain = daily close/preclose with known flat suspensions continuity; only common local segment/actual finite histories for matched comparison. Full actual universe true breadth separate. Compare original 23 fresh dips using prior day only, old actual map may have distinct stock membership.',caveat='source provider BaoStock can still have data errors; threshold disagreement is data sensitivity, not trading signal benefit.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (U/'result.json').exists():time.sleep(40)
A=np.load(U/'official_daily_safe.npz');L=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');Z=np.load(R/'dot_weekly_actual_market_20270102/weekly_verified_adjusted.npz');D=list(A['dates']);assert D==[str(pd.Timestamp(str(x)).date()) for x in L['dates']]
ca=list(A['codes']);cl=list(L['codes']);ci={c:k for k,c in enumerate(ca)};pairs=[(j,ci[c]) for j,c in enumerate(cl) if c in ci];li=np.array([x[0] for x in pairs]);ai=np.array([x[1] for x in pairs])
close=A['close'][:,ai].astype(np.float64);ref=A['preclose'][:,ai].astype(np.float64);trade=A['trade'][:,ai];st=A['st'][:,ai];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<1e-7);lr=np.where(good,np.log(close/ref),np.where(flat,0.,np.nan))
local=Z['adj_close'][:,li].astype(np.float64);seg=Z['segment'][:,li];valid=L['valid'][:,li];B=pd.read_csv(U/'daily_breadth_aggregate.csv')
rows=[]
for h in [5,20]:
 T=pd.DataFrame(lr).rolling(h,min_periods=h).sum().to_numpy()
 actual_full=B[B.excluded_group==-1].set_index('date').reindex(D)['b'+str(h)].to_numpy()
 peer=B[B.excluded_group>=0].pivot(index='date',columns='excluded_group',values='b'+str(h)).reindex(D).to_numpy()
 for j,dt in enumerate(D):
  if j<h:continue
  old=np.log(local[j]/local[j-h]);ok=good[j]&(st[j]==0)&valid[j]&np.isfinite(T[j])&np.isfinite(old)&(seg[j]==seg[j-h])
  if not ok.any():continue
  a=float((T[j,ok]>0).mean());b=float((old[ok]>0).mean());c=actual_full[j];pr=peer[j];assert np.isfinite(pr).all()
  rows.append(dict(date=dt,h=h,matched_stocks=int(ok.sum()),actual_matched=a,local_matched=b,actual_full=c,ref_effect=a-b,universe_effect=c-a,combined_effect=c-b,peer_min=float(pr.min()),peer_max=float(pr.max()),peer_range=float(pr.max()-pr.min()),actual_20=bool(c<=.2),local_20=bool(b<=.2),actual_40=bool(c<=.4),local_40=bool(b<=.4),actual_60=bool(c>=.6),local_60=bool(b>=.6),peer_unanimous20=bool((pr<=.2).all() or (pr>.2).all()),peer_unanimous40=bool((pr<=.4).all() or (pr>.4).all()),peer_unanimous60=bool((pr>=.6).all() or (pr<.6).all())))
Q=pd.DataFrame(rows);Q.to_csv(O/'daily_aggregate.csv',index=False);out=[]
for (h,pe),V in pd.concat([Q.assign(period='all'),Q.assign(period=np.where(Q.date<'2024-01-01','early',np.where(Q.date<='2026-08-06','recent','late')))]).groupby(['h','period']):
 row=dict(h=h,period=pe,dates=len(V),mean_matched=V.matched_stocks.mean(),ref_mae=V.ref_effect.abs().mean(),universe_mae=V.universe_effect.abs().mean(),combined_mae=V.combined_effect.abs().mean(),combined_p95=V.combined_effect.abs().quantile(.95),peer_range_p95=V.peer_range.quantile(.95))
 for k in [20,40,60]:row['flips'+str(k)]=int((V['actual_'+str(k)]!=V['local_'+str(k)]).sum());row['peer_disagree'+str(k)]=int((~V['peer_unanimous'+str(k)]).sum())
 out.append(row)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
N=pd.read_csv(R/'dot_v193_breadth_extra_20270102/v193_breadth_map.csv');m={d:i for i,d in enumerate(D)};P=Q[Q.h==5].set_index('date');events=[]
for z in N.itertuples():
 j=m[z.day]-1;v=P.loc[D[j]];events.append(dict(signal_day=z.day,prior_day=D[j],old_broad=bool(z.broad),actual_broad=bool(v.actual_20),matched_broad=bool(v.actual_matched<=.2),actual_full=v.actual_full,local=v.local_matched,peer_min=v.peer_min,peer_max=v.peer_max,peer_unanimous=v.peer_unanimous20))
E=pd.DataFrame(events);E.to_csv(O/'native_dip_prior_audit.csv',index=False);(O/'result.json').write_text(json.dumps(dict(dates=len(Q),common_codes=len(pairs),native_dips=len(E),native_flips=int((E.old_broad!=E.actual_broad).sum()),daily_source_sha=hashlib.sha256((U/'daily_breadth_aggregate.csv').read_bytes()).hexdigest()),indent=2));print(S.round(5).to_string(index=False),flush=True);print(E[E.old_broad!=E.actual_broad].to_string(index=False),flush=True)


