from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_jump_new_sample_20270101"
sys.path.insert(0,str(R/"lib"));import pyarrow.parquet as pq
f=O/"hf_510300_20260820.parquet";assert f.stat().st_size==10007802
p=pq.ParquetFile(f);t=p.read_row_group(p.num_row_groups-1,columns=["timestamp","close","volume"])
ts=pd.DatetimeIndex(t["timestamp"].to_numpy());x=pd.DataFrame({"ts":ts,"close":t["close"].to_numpy(),"volume":t["volume"].to_numpy()});x["day"]=x.ts.dt.normalize()
old=pq.ParquetFile(R/"v64/data/510300.pq").read(columns=["timestamp","close","volume"])
oldts=pd.DatetimeIndex(old["timestamp"].to_numpy());o=pd.DataFrame(dict(ts=oldts,oldclose=old["close"].to_numpy(),oldvolume=old["volume"].to_numpy()))
over=x[(x.day>="2026-06-01")&(x.day<="2026-08-06")].merge(o,on="ts",validate="one_to_one")
assert len(over)>10000
print("overlap rows",len(over),"close matches",int(np.isclose(over.close,over.oldclose,rtol=0,atol=1e-8).sum()),"volume matches",int(np.isclose(over.volume,over.oldvolume,rtol=0,atol=1e-8).sum()),flush=True)
# require exact overlap; discrepancy is reported rather than silently changing baseline
assert np.allclose(over.close,over.oldclose,rtol=0,atol=1e-8) and np.allclose(over.volume,over.oldvolume,rtol=0,atol=1e-8)
new=x[x.day>"2026-08-06"].copy()
dates=pd.DatetimeIndex(new.day.unique())
for d,z in new.groupby("day"):
 assert len(z)==241 and z.ts.dt.strftime("%H:%M").tolist()==[f"{m//60:02d}:{m%60:02d}" for m in list(range(570,691))+list(range(781,901))]
# Exact existing point-in-time reference through cutoff. New data has no verified action reference; raw continuation is diagnostic only.
days=pd.DatetimeIndex(pd.read_csv(R/"v64/data/calendar.csv",parse_dates=["date"]).date);pc=o.oldclose.to_numpy().reshape(-1,241);pv=o.oldvolume.to_numpy().reshape(-1,241)
a=pd.read_csv(R/"v64/data/actions.csv",dtype={"code":str},parse_dates=["date"]);cash=np.zeros(len(days));split=np.ones(len(days))
for r in a[a.code=="510300"].itertuples():i=days.get_loc(r.date);cash[i]=r.cash;split[i]=r.split
ref=(np.r_[pc[0,-1],pc[:-1,-1]]-cash)/split;adj=np.cumprod(pc[:,-1]/ref);ten=np.r_[adj[0],adj[:-1]]/ref*pc[:,30]
allclose=list(adj);morn=list(pv[:,:31].sum(axis=1));rawscores=list((ten/pd.Series(adj).shift(3).to_numpy()-1)[((ten/pd.Series(adj).shift(3).to_numpy()-1)>.025)&~((ten/pd.Series(adj).shift(10).to_numpy()-1)<-.04)])
# native continuous original final remaining period (confirmed state from historical ledger)
log=pd.read_csv(R/"v193/original/strict/minutes.csv");assert log.iloc[-1].day=="2026-08-06";left=int(log.iloc[-1].left);lastprice=pc[-1,-1];rows=[]
for day,z in new.groupby("day"):
 cl=z.close.to_numpy();vol=z.volume.to_numpy();v=float(vol[:31].sum())
 # raw reference (no new corporate actions asserted). Need action verification before claiming live-like result.
 scale=allclose[-1]/lastprice;anchor=scale*cl[30];end=scale*cl[-1]
 et3=anchor/allclose[-3]-1;et10=anchor/allclose[-10]-1;vr=v/np.median(morn[-20:])
 dip=et10<-.04;jump=et3>.025;strength=et3>float(np.median(rawscores[-20:]));fresh=(left==0 and jump and not dip);oldleft=left
 left=left-1 if left else 11 if dip else 2 if jump else 0
 if jump and not dip:rawscores.append(et3)
 rows.append(dict(day=str(day.date()),et3=et3,et10=et10,volume_ratio=vr,raw_dip=dip,raw_jump=jump,prior_left=oldleft,remaining=left,fresh_jump=fresh,strength=strength,low_volume=vr<1))
 allclose.append(end);lastprice=cl[-1];morn.append(v)
out=pd.DataFrame(rows);out.to_csv(O/"hf_etf_later_signals.csv",index=False)
print(out.to_string(index=False,float_format=lambda x:f"{x:.6f}"),flush=True)
print("new complete ETF days",len(dates),"fresh jump",int(out.fresh_jump.sum()),"raw jump",int(out.raw_jump.sum()),"known stock data: only Aug7 morning, no completed outcomes",flush=True)
(O/"hf_etf_audit.json").write_text(json.dumps(dict(source="https://huggingface.co/datasets/neigezhu/china-etf-1min-ohlcv",sha256=hashlib.sha256(f.read_bytes()).hexdigest(),overlap_rows=len(over),close_match=int(np.isclose(over.close,over.oldclose,rtol=0,atol=1e-8).sum()),volume_match=int(np.isclose(over.volume,over.oldvolume,rtol=0,atol=1e-8).sum()),new_days=len(dates),fresh_jump=int(out.fresh_jump.sum()),raw_jump=int(out.raw_jump.sum()),raw_ref_assumption=True,stock_outcomes_available=False),indent=2),encoding="utf8")

