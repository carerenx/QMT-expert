from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_breadth_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
s=(R/'dot_actual_daily_state_strategy_20270102/study.py').read_text(encoding='utf8').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_actual_size_cohort_breadth_20270102'")
exec(compile(s,'verified_full_daily_data','exec'),globals())
protocol=dict(scope='transparent size cohorts, NOT exact index constituents. All actual historical 5571 stocks, mainboard only sh.60/sz.00, actual observed prior 20 days continuous reference returns, non-ST and traded at month close, historical share cap lag120 calendar days per prior audit, prior20 median amount>=1e8. At each month-end rank 20-day median estimated cap, top300 large and up to next500 mid; liquidity shortage leaves missing mid members, skip month if fewer than650 eligible rather than relax liquidity, use ONLY from following trading day, no current members or future data. Derive internal breadth based on actual known membership and real references, active non-ST. This bypasses historical index archive staleness without pretending to replicate official indices. Compare overlap to strict-fresh provider indices; daily states evaluated separately.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
median_cap=pd.DataFrame(cap).rolling(20,min_periods=20).median().to_numpy(dtype=np.float32);main=np.array([c.startswith('sh.60') or c.startswith('sz.00') for c in C]);M=np.zeros((len(d),n,2),bool);P=[];snap=[];date0=pd.Series(d,index=d);month_end=date0.groupby(d.to_period('M')).max().to_list()
for i,day in enumerate(month_end):
 j=d.get_loc(day)
 if j<20 or j+1==len(d):continue
 end=d.get_loc(month_end[i+1])+1 if i+1<len(month_end) else len(d)
 ok=main&good[j]&(st[j]==0)&np.isfinite(r20[j])&np.isfinite(median_cap[j])&(median_cap[j]>0)&(liq[j]>=1e8)
 ix=np.flatnonzero(ok);
 if len(ix)<650: P.append(dict(request=str(day.date()),eligible=len(ix),large_cap_min=np.nan,mid_cap_max=np.nan,mid_cap_min=np.nan));continue
 ix=sorted(ix,key=lambda k:(-median_cap[j,k],C[k]));a=np.array(ix[:300]);b=np.array(ix[300:800]);assert not set(a)&set(b);M[j+1:end,a,0]=True;M[j+1:end,b,1]=True
 for k,a0 in enumerate([a,b]):
  for rank,x in enumerate(a0):snap.append(dict(request=str(day.date()),cohort=['large','mid'][k],rank=rank+1,code=C[x],median_cap=float(median_cap[j,x])))
 P.append(dict(request=str(day.date()),eligible=len(ix),large_cap_min=float(median_cap[j,a[-1]]),mid_cap_max=float(median_cap[j,b[0]]),mid_cap_min=float(median_cap[j,b[-1]])))
pd.DataFrame(snap).to_csv(O/'membership_codes.csv',index=False);pd.DataFrame(P).to_csv(O/'snapshot_summary.csv',index=False);np.savez_compressed(O/'cohorts_safe.npz',dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),codes=np.array(C,dtype='U12'),cohorts=np.array(['large','mid']),membership=M)
rows=[]
for h,z in [(5,r5),(20,r20)]:
 for j,date in enumerate(d):
  if j<20 or not M[j].any():continue
  for k,nm in enumerate(['large','mid']):
   q=M[j,:,k]&good[j]&(st[j]==0)&np.isfinite(z[j])
   if q.sum()<([300,500][k]*.7):continue
   rows.append(dict(date=str(date.date()),h=h,cohort=nm,known=int(q.sum()),breadth=float((z[j,q]>0).mean()),median_return=float(np.median(np.expm1(z[j,q]))),mean_return=float(np.expm1(z[j,q]).mean())))
B0=pd.DataFrame(rows);B0.to_csv(O/'cohort_breadth.csv',index=False)
P0=R/'dot_actual_index_constituent_audit_20270102';N=np.load(P0/'membership_safe.npz');assert list(N['codes'])==C and list(N['dates'])==list(d.strftime('%Y-%m-%d'));NM=N['membership'];F0=pd.read_csv(R/'dot_actual_constituent_freshness_gate_20270102/freshness_daily.csv');F0=F0[F0.lag==0].set_index('date');ov=[]
for j,date in enumerate(d):
 if not M[j].any() or not F0.loc[str(date.date()),'fresh_stock_pools']:continue
 for k,nm in enumerate(['large','mid']):
  a=M[j,:,k];b=NM[j,:,k+1];ov.append(dict(date=str(date.date()),cohort=nm,our=int(a.sum()),provider=int(b.sum()),overlap=int((a&b).sum()),jaccard=(a&b).sum()/(a|b).sum()))
O0=pd.DataFrame(ov);O0.to_csv(O/'strict_overlap.csv',index=False);(O/'result.json').write_text(json.dumps(dict(snapshots=len(P),memberships=len(snap),breadth_rows=len(B0),strict_overlap_days=O0.date.nunique(),matrix_sha=hashlib.sha256((O/'cohorts_safe.npz').read_bytes()).hexdigest(),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(O0.groupby('cohort')[['overlap','jaccard']].agg(['mean','min','max']).round(3).to_string(),flush=True)



