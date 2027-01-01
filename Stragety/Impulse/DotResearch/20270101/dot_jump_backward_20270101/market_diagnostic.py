from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_jump_backward_20270101"
sys.path.insert(0,str(R/"lib"));import pyarrow.parquet as pq
f=R/"dot_jump_new_sample_20270101/hf_510300_20260820.parquet"
tab=pq.ParquetFile(f).read(columns=["timestamp","high","low","close","volume"])
ts=pd.DatetimeIndex(tab["timestamp"].to_numpy());day=ts.normalize()
schedule=np.array(list(range(570,691))+list(range(781,901)))
assert ts.is_unique and ts.is_monotonic_increasing
cal=pd.DatetimeIndex(day.unique());assert len(ts)==len(cal)*241
assert np.array_equal((ts.hour*60+ts.minute).to_numpy().reshape(-1,241),np.tile(schedule,(len(cal),1)))
a={k:tab[k].to_numpy().reshape(-1,241).astype(float) for k in ["close","high","low","volume"]}
assert np.isfinite(a["close"]).all() and (a["close"]>0).all()
old=pq.ParquetFile(R/"v64/data/510300.pq").read(columns=["timestamp","close","volume"])
oldts=pd.DatetimeIndex(old["timestamp"].to_numpy());pos=ts.get_indexer(oldts);assert (pos>=0).all()
close_match=int(np.isclose(a["close"].ravel()[pos],old["close"].to_numpy(),rtol=0,atol=1e-8).sum())
vol_match=int(np.isclose(a["volume"].ravel()[pos],old["volume"].to_numpy(),rtol=0,atol=1e-8).sum())
cash=np.zeros(len(cal))
for d,c in {"2015-01-20":.035,"2016-01-20":.051,"2017-01-23":.055,"2018-01-23":.046,"2019-01-16":.059,"2019-12-11":.062,"2021-01-18":.072,"2022-01-19":.075,"2023-01-16":.064,"2024-01-18":.069,"2025-06-18":.088,"2026-01-19":.123}.items():cash[cal.get_loc(d)]=c
pc=a["close"];ref=np.r_[pc[0,-1],pc[:-1,-1]]-cash;adj=np.cumprod(pc[:,-1]/ref);scale=np.r_[adj[0],adj[:-1]]/ref
ten=scale*pc[:,30];et3=ten/pd.Series(adj).shift(3).to_numpy()-1;et10=ten/pd.Series(adj).shift(10).to_numpy()-1
vol=a["volume"][:,:31].sum(axis=1);vr=vol/pd.Series(vol).rolling(20).median().shift(1).to_numpy()
raw=(et3>.025)&~(et10<-.04)&np.isfinite(vr)&(vr>0)
# V306 clock: raw triggers can recur while active, only fresh episodes are evaluated
left=0;rows=[];clock=[]
for i,d in enumerate(cal):
 dip=bool(et10[i]<-.04);jump=bool(et3[i]>.025);fresh=left==0 and jump and not dip
 oldleft=left;left=left-1 if left else 11 if dip else 2 if jump else 0
 prior=np.flatnonzero(raw[:i])[-20:]
 eligible=bool(fresh and raw[i] and len(prior)>=12 and i+3<len(cal))
 clock.append(dict(day=str(d.date()),raw=bool(raw[i]),dip=dip,fresh=fresh,left=left,prior_left=oldleft,eligible=eligible,et3=et3[i],et10=et10[i]))
 if not eligible:continue
 threshold=np.median(et3[prior]);e=i+3
 hi=a["high"][i,31]*scale[i];lo=a["low"][e,31]*scale[e]
 rows.append(dict(day=str(d.date()),exit=str(cal[e].date()),score=et3[i],threshold=threshold,history_n=len(prior),latest_prior=str(cal[prior[-1]].date()),strength=et3[i]>threshold,low_volume=vr[i]<1,vr=vr[i],close_return=pc[e,31]*scale[e]/(pc[i,31]*scale[i])-1,worst_bar_return=lo/hi-1,prior_left=oldleft))
Z=pd.DataFrame(rows);Z=Z[(Z.day<"2020-01-01")&(Z.exit<"2020-01-01")].copy();Z.to_csv(O/"events.csv",index=False)
C=pd.DataFrame(clock);C[C.day<"2020-01-01"].to_csv(O/"signal_calendar.csv",index=False)
assert (Z.latest_prior<Z.day).all() and (Z.history_n>=12).all()
rng=np.random.default_rng(20270101);s=[]
for period,J in [("all",Z),("2015-2017",Z[Z.day<"2018-01-01"]),("2018-2019",Z[Z.day>="2018-01-01"])]:
 for col in ["strength","low_volume"]:
  for ret in ["close_return","worst_bar_return"]:
   for cost in [0,.002]:
    J=J.copy();r=J[ret].to_numpy()-cost; keep=J[col].to_numpy(bool);n=len(J);k=int(keep.sum());delta=np.where(keep,r,0)-r
    if n==0:continue
    # random controls condition on selected count in each calendar year
    year=J.day.str[:4].to_numpy();counts=[(np.flatnonzero(year==y),int(keep[year==y].sum())) for y in np.unique(year)]
    draws=np.zeros(10000)
    for ids,k_y in counts:
      for j in range(len(draws)):draws[j]+=r[rng.choice(ids,k_y,replace=False)].sum()/n
    actual=(r*keep).mean();pct=(draws<actual-1e-12).mean()+.5*(abs(draws-actual)<=1e-12).mean()
    s.append(dict(period=period,rule=col,ret=ret,cost=cost,n=n,kept=k,base=r.mean(),filtered=actual,delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else None,kept_mean=r[keep].mean() if k else None,skip_mean=r[~keep].mean() if k<n else None,year_random=draws.mean(),percentile=pct))
S=pd.DataFrame(s);S.to_csv(O/"summary.csv",index=False)
meta=dict(source=str(f.name),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),full_days=len(cal),days_pre2020=int((cal<"2020-01-01").sum()),overlap=len(oldts),close_match=close_match,volume_match=vol_match,raw_pre2020=int(C[C.day<"2020-01-01"].raw.sum()),fresh_pre2020=int(C[C.day<"2020-01-01"].fresh.sum()),eligible=len(Z),first=Z.day.min(),last=Z.day.max(),dividend_source="https://fund.stockstar.com/funds/f10/fundfh_510300.html",data_source="https://huggingface.co/datasets/neigezhu/china-etf-1min-ohlcv")
(O/"audit.json").write_text(json.dumps(meta,indent=2),encoding="utf8");print(json.dumps(meta,indent=2));print(S[(S.ret=="worst_bar_return")&(S.cost==.002)].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"));print("Events by year",Z.groupby(Z.day.str[:4]).size().to_dict())
