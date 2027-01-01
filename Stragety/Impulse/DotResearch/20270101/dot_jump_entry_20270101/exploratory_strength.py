from pathlib import Path
import sys,hashlib,json
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_entry_20270101"
sys.path.insert(0,str(ROOT/"lib"));import pyarrow.parquet as pq
folder=ROOT/"v64/data";cal=pd.DatetimeIndex(pd.read_csv(folder/"calendar.csv",parse_dates=["date"]).date)
t=pq.ParquetFile(folder/"510300.pq").read(columns=["close","volume"])
close,v=[t[k].to_numpy().reshape(-1,241) for k in ["close","volume"]]
a=pd.read_csv(folder/"actions.csv",dtype={"code":str},parse_dates=["date"]);cash=np.zeros(len(cal));split=np.ones(len(cal))
for x in a[a.code=="510300"].itertuples():i=cal.get_loc(x.date);cash[i]=x.cash;split[i]=x.split
ref=(np.r_[close[0,-1],close[:-1,-1]]-cash)/split
adj=np.cumprod(close[:,-1]/ref);ten=np.r_[adj[0],adj[:-1]]/ref*close[:,30]
et3=ten/pd.Series(adj).shift(3).to_numpy()-1
et10=ten/pd.Series(adj).shift(10).to_numpy()-1
mv=v[:,:31].sum(axis=1);vr=mv/pd.Series(mv).rolling(20).median().shift(1).to_numpy()
raw=(et3>.025)&~(et10<-.04)&np.isfinite(vr)&(vr>0)
S=pd.read_csv(OUT/"features_frozen.csv",dtype={"day":str});o=S[S.group=="original"]
rows=[]
for r in o.sort_values("day").itertuples():
    i=cal.get_loc(r.day);assert raw[i] and abs(et3[i]-r.et3)<1e-10 and abs(vr[i]-r.volume_ratio)<1e-10
    prior=np.flatnonzero(raw[:i])[-20:]
    for rule,arr in [("strength",et3),("price_volume_ratio",et3/vr)]:
        if len(prior)<12:continue
        threshold=float(np.median(arr[prior]));score=float(arr[i])
        rows.append(dict(start=r.day,sample=r.sample,rule=rule,score=score,threshold=threshold,keep=score>threshold,history_n=len(prior),max_history_day=str(cal[prior[-1]].date())))
P=pd.DataFrame(rows);P.to_csv(OUT/"exploratory_strength_signals.csv",index=False);assert (P.max_history_day<P.start).all()
C=pd.read_csv(OUT/"opportunities.csv");B=C[C.rule=="volume"][["group","start","sample","pressure","base","base_dd","settled","guarded"]]
Z=B.merge(P,on=["start","sample"]);summ=[]
for (g,pr,rule),z in Z.groupby(["group","pressure","rule"]):
    m=z[z["sample"]=="main"];sup=z[z["sample"]=="supplemental"]
    for period,q in [("main",m),("early",m[m.start<"2024-01-01"]),("late",m[m.start>="2024-01-01"]),("supplemental",sup)]:
        if q.empty:continue
        q=q.sort_values("start");n=len(q);r=q.base.to_numpy();keep=q.keep.to_numpy(bool);k=int(keep.sum());net=r*keep;delta=net-r
        expected=r.mean()*k/n;seed=int.from_bytes(hashlib.sha256(f"20270101/{rule}/{g}/{pr}/{period}".encode()).digest()[:8],"little");rng=np.random.default_rng(seed)
        draws=np.array([r[rng.choice(n,k,replace=False)].sum()/n for _ in range(500)])
        actual=net.mean();pct=(draws<actual-1e-12).mean()+.5*(abs(draws-actual)<=1e-12).mean()
        curve=np.r_[1,np.cumprod(1+net)];base=np.r_[1,np.cumprod(1+r)]
        summ.append(dict(group=g,pressure=pr,rule=rule,period=period,n=n,kept=k,net=actual,base=r.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else None,kept_mean=r[keep].mean() if k else None,skip_mean=r[~keep].mean() if k<n else None,expected=expected,timing=actual-expected,percentile=pct,compound=curve[-1]-1,base_compound=base[-1]-1,dd=(curve/np.maximum.accumulate(curve)-1).min(),base_dd=(base/np.maximum.accumulate(base)-1).min()))
X=pd.DataFrame(summ);X.to_csv(OUT/"exploratory_strength_summary.csv",index=False)
print("signals",len(P),"raw history",P.history_n.min(),P.history_n.max());print(X[(X.group.isin(["original","external"]))&(X.pressure=="strict")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))

