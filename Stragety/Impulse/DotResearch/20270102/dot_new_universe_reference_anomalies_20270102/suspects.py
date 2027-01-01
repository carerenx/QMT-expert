from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_new_universe_reference_anomalies_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);d=pd.DatetimeIndex(pd.to_datetime(A['dates']));fixed=A['fixed'];raw=A['close'];ref=Z['ref'];valid=A['valid'];basic=pd.read_csv(R/'dot_historical_listing_age_20270102'/'stock_basic.csv',dtype=str).set_index('code');ipo=pd.to_datetime(basic.loc[C].ipoDate).to_numpy()
age=(d.to_numpy()[:,None]-ipo[None,:]).astype('timedelta64[D]').astype(np.int32);r=np.divide(raw,ref,out=np.full(raw.shape,np.nan),where=valid&np.isfinite(ref)&(ref>0))-1
high=np.array([c.startswith(('sh.688','sh.689','sz.300','sz.301')) for c in C]);chi=np.array([c.startswith(('sz.300','sz.301')) for c in C])
limit=np.where(high[None,:],.20,.10)+np.where((d.to_numpy()[:,None]<np.datetime64('2020-08-24'))&chi[None,:],-.10,0.)
# 1 full tick safety allowance. Trigger is suspicion, not automatic invalidity: relist, resumption etc may be genuinely unlimited.
buffer=np.divide(.011,ref,out=np.full(ref.shape,np.inf),where=ref>0)
mask=valid&(age>=60)&(abs(r)>limit+buffer+.0001)
rows=[]
for i,k in zip(*np.where(mask)):
 rows.append(dict(code=C[k],date=str(d[i].date()),fixed=bool(fixed[k]),age=int(age[i,k]),inferred_ret=float(r[i,k]),inferred_ref=float(ref[i,k]),close=float(raw[i,k]),limit=float(limit[i,k]),excess=float(abs(r[i,k])-limit[i,k]-buffer[i,k])))
P=pd.DataFrame(rows);P.to_csv(O/'suspects_local.csv',index=False);S=P.assign(year=P.date.str[:4]).groupby(['year','fixed']).agg(records=('code','size'),codes=('code','nunique'),max_excess=('excess','max')).reset_index();S.to_csv(O/'summary.csv',index=False);print(S.to_string(index=False));print('new',len(P[~P.fixed]),'fixed',len(P[P.fixed]),flush=True)

