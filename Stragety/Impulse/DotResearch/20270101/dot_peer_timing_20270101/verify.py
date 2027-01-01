from pathlib import Path
import json,csv,statistics,collections,hashlib,math,sys
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=ROOT/"dot_peer_timing_20270101"
sys.path.insert(0,str(ROOT/"lib"));import pyarrow.parquet as pq
def load(name):return json.loads((O/name).read_text(encoding="utf-8"))
def rd(name):
    with (O/name).open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
r=load("result.json");roll=load("rolling_result.json");direction=load("directional_result.json")
days=pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
idx={str(x.date()):i for i,x in enumerate(days)}
pairs=[("peer_rounds.csv",r["summary"],("pool","scope","period","group","formula"),"n"),
       ("rolling_rounds.csv",roll["summary"],("pool","scope","period","model"),"n"),
       ("directional_rounds.csv",direction["summary"],("pool","scope","period","group"),"n")]
counts={}
for file,summary,key,nfield in pairs:
    rows=rd(file);counts[file]=len(rows);g=collections.defaultdict(list)
    for t in rows:
        assert 3<=int(t["n"])<=5 and len(t["names"].split())==int(t["n"]) and len(set(t["names"].split()))==int(t["n"])
        assert abs(float(t["net06"])-float(t["gross"])+.006*int(t["n"])/5)<1e-10
        g[tuple(t[k] for k in key)].append(t)
    for s in summary:
        rr=sorted(g[tuple(s[k] for k in key)],key=lambda x:x["start"])
        assert len(rr)==s[nfield]
        for i,t in enumerate(rr):
            assert 1<=idx[t["end"]]-idx[t["start"]] <= (5 if t.get("formula")=="breakout" else 3)
            if i:assert rr[i-1]["end"]<t["start"]
        if rr:
            assert abs(statistics.mean(float(t["net06"]) for t in rr)-s["net06"])<1e-12
            if len(rr)>3:
                seq=[float(t["net06"]) for t in rr] if file!="peer_rounds.csv" else [float(t["gross"])-float(t["own"]) for t in rr]
                assert abs(statistics.mean(sorted(seq)[:-3])-s["trim3"])<1e-12
assert counts["peer_rounds.csv"]==r["paths"] and counts["rolling_rounds.csv"]==roll["rounds"] and counts["directional_rounds.csv"]==direction["rounds"]
fitrows=rd("rolling_model_fits.csv");dirfits=rd("directional_fits.csv");links=rd("directional_links.csv")
assert len(fitrows)==roll["n_fits"] and len(dirfits)==direction["fits"] and len(links)==direction["links"]
for x in fitrows:
    assert idx[x["last_train_exit"]]<idx[x["month_start"]] and idx[x["last_train_exit"]]==idx[x["last_train_entry"]]+3
    assert idx[x["month_start"]]-idx[x["first_train"]]<=120 and int(x["n_training_days"])>=30
for x in dirfits:assert x["train_exit"]<x["month_start"] and int(x["train_n"])>=60
for x in links:assert x["last_training_exit"]<x["month_start"] and float(x["min_leading"])>=.10
fgroup=collections.defaultdict(list)
for x in fitrows:fgroup[x["pool"],x["month"]].append(x)
assert all(len(v)==3 and len({x["n_samples"] for x in v})==1 and len({x["last_train_entry"] for x in v})==1 for v in fgroup.values())
bread=rd("breadth_rounds.csv");assert len(bread)==r["breadth_paths"]
for s in r["breadth"]:
    rr=[v for v in bread if all(v[k]==s[k] for k in ("formula","scope","period"))]
    assert len(rr)==s["n"]
    if rr:assert abs(statistics.mean(float(v["etf"]) for v in rr)-.003-s["etf03"])<1e-12
# Reconstruct historical residual correlations independently at three prespecified representative month cuts.
monthly=rd("monthly_neighbors.csv")
assert len(monthly)==r["links"]
mmap={(l["pool"],l["month"],l["code"]):l for l in monthly}
sample=("2021-01","2024-09","2026-07")
def ratios(code,folder,acts):
    raw=pq.ParquetFile(folder/(code+".pq")).read(columns=["close"])
    close=raw["close"].to_numpy().reshape(-1,241)[:,-1]
    if code!="510300":close=close.round(2)
    ref=np.r_[close[0],close[:-1]].copy()
    for e in acts[acts.code==code].itertuples():
        i=days.get_loc(pd.Timestamp(e.date));ref[i]=(ref[i]-e.cash)/e.split
    special={"000728":("2020-10-22",9.36),"600179":("2020-12-07",5.09)}
    if code in special:
        k,v=special[code];ref[days.get_loc(pd.Timestamp(k))]=v
    return np.log(close/ref)
market=ratios("510300",ROOT/"v64/data",pd.read_csv(ROOT/"v64/data/actions.csv",dtype={"code":str}))
verified=0;missing=0
for pool,folder,n in [("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123),("C",ROOT/"v73/C/data",127),("D",ROOT/"v73/D/data",123)]:
    aud=pd.read_csv(folder/"audit.csv",dtype={"code":str});codes=sorted(c for c in aud.loc[aud.accepted,"code"] if c!="510300")
    actions=pd.read_csv(folder/"actions.csv",dtype={"code":str})
    R=np.stack([ratios(c,folder,actions) for c in codes],axis=1)
    for month in sample:
        j=days.searchsorted(pd.Timestamp(month+"-01"))
        x=market[j-60:j];x=x-x.mean();Y=R[j-60:j];Y=Y-Y.mean(axis=0)
        z=Y-np.outer(x,(x@Y)/(x@x));den=np.linalg.norm(z,axis=0)
        with np.errstate(divide="ignore",invalid="ignore"): C=(z.T@z)/np.outer(den,den)
        for k,c in enumerate(codes):
            expected=sorted((q for q in range(n) if q!=k and np.isfinite(C[k,q]) and C[k,q]>=.30),key=lambda q:(-C[k,q],codes[q]))[:5]
            row=mmap.get((pool,month,c))
            if len(expected)<3:assert row is None;missing+=1;continue
            assert row is not None and row["peers"].split()==[codes[q] for q in expected]
            other=sorted((q for q in range(n) if q!=k and np.isfinite(C[k,q])),key=lambda q:hashlib.sha256(f"{month}/{c}/{codes[q]}".encode("ascii")).digest())[:len(expected)]
            assert row["random"].split()==[codes[q] for q in other]
            assert abs(float(row["corr"])-statistics.mean(float(C[k,q]) for q in expected))<1e-10
            verified+=1
    print(pool,"sample month groups verified",flush=True)
proof=dict(rows=counts,rolling_training_month_groups=len(fgroup),rolling_fit_cutoffs=len(fitrows),directional_fit_cutoffs=len(dirfits),
           directional_links=len(links),breadth_paths=len(bread),sample_peer_links_verified=verified,no_group_confirmed=missing,sample_months=sample)
(O/"verification.json").write_text(json.dumps(proof,indent=2),encoding="utf-8")
print(json.dumps(proof,indent=2))

