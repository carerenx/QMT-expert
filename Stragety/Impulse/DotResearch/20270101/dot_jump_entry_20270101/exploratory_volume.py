from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_entry_20270101"
F=pd.read_csv(OUT/"features_frozen.csv")
C=pd.read_csv(OUT/"opportunities.csv")
V=C[C.rule=="volume"].copy();V["keep"]=~V.keep;V["net"]=V.base.where(V.keep,0.);V["rule"]="low_volume"
out=[]
def parts(z):
    m=z[z["sample"]=="main"];s=z[z["sample"]=="supplemental"]
    return [("main",m),("early",m[m.start<"2024-01-01"]),("late",m[m.start>="2024-01-01"]),("supplemental",s)]
for (g,pr),z in V.groupby(["group","pressure"]):
    for period,q in parts(z):
        q=q.sort_values("start");n=len(q);kept=int(q.keep.sum());a=q.net.mean();base=q.base.mean()
        kr=q[q.keep].base.to_numpy();sr=q[~q.keep].base.to_numpy();delta=q.net-q.base
        expected=base*kept/n
        seed=int.from_bytes(hashlib.sha256(f"20270101/lowvol/{g}/{pr}/{period}".encode()).digest()[:8],"little")
        rng=np.random.default_rng(seed);rr=q.base.to_numpy()
        draws=np.array([rr[rng.choice(n,kept,replace=False)].sum()/n for _ in range(500)])
        pct=(draws<a-1e-12).mean()+.5*(abs(draws-a)<=1e-12).mean()
        qcurve=np.r_[1,np.cumprod(1+q.net)];bc=np.r_[1,np.cumprod(1+q.base)]
        out.append(dict(group=g,pressure=pr,period=period,n=n,kept=kept,net=a,base=base,delta=delta.mean(),trim3=np.sort(delta.to_numpy())[:-3].mean(),kept_mean=np.mean(kr) if len(kr) else None,kept_trim3=np.sort(kr)[:-3].mean() if len(kr)>3 else None,skip_mean=np.mean(sr) if len(sr) else None,expected=expected,timing=a-expected,percentile=pct,compound=qcurve[-1]-1,base_compound=bc[-1]-1,dd=(qcurve/np.maximum.accumulate(qcurve)-1).min(),base_dd=(bc/np.maximum.accumulate(bc)-1).min()))
S=pd.DataFrame(out);S.to_csv(OUT/"exploratory_low_volume.csv",index=False)
# Same market characteristics shared across groups: matched dates selected without outcomes.
f=F[(F.group=="original")&(F["sample"]=="main")].copy().sort_values("day")
xcols=["et3","morning_ret","prior_trend"]; mu=f[xcols].mean();sd=f[xcols].std(ddof=0).replace(0,1.)
f["period"]=np.where(f.day<"2024-01-01","early","late")
pairs=[];unmatched=[]
for low in f[~f.volume].itertuples():
    prior=[r["high"] for r in pairs]
    eligible=f[f.volume&(f.period==low.period)&(f.trend==low.trend)&(f.morning==low.morning)&~f.day.isin(prior)].copy()
    if eligible.empty:unmatched.append(dict(day=low.day,period=low.period,trend=low.trend,morning=low.morning));continue
    lv=pd.Series({k:getattr(low,k) for k in xcols})
    eligible["distance"]=np.sqrt((((eligible[xcols]-lv)/sd)**2).sum(axis=1))
    h=eligible.sort_values(["distance","day"]).iloc[0]
    pairs.append(dict(low=low.day,high=h.day,period=low.period,trend=low.trend,morning=low.morning,distance=h.distance,low_ratio=low.volume_ratio,high_ratio=h.volume_ratio,**{f"low_{k}":getattr(low,k) for k in xcols},**{f"high_{k}":h[k] for k in xcols}))
pd.DataFrame(pairs).to_csv(OUT/"lowvol_matched_dates.csv",index=False)
pd.DataFrame(unmatched).to_csv(OUT/"lowvol_unmatched_dates.csv",index=False)
matched=[]
for (g,pr),z in V.groupby(["group","pressure"]):
    base=z.set_index("start").base
    for p in pairs:
        a=base[p["low"]];b=base[p["high"]]
        matched.append(dict(group=g,pressure=pr,low=p["low"],high=p["high"],period=p["period"],lowret=a,highret=b,delta=a-b))
M=pd.DataFrame(matched);M.to_csv(OUT/"lowvol_matched_returns.csv",index=False)
ms=[]
for (g,pr),z in M.groupby(["group","pressure"]):
    for period,q in [("main",z),("early",z[z.period=="early"]),("late",z[z.period=="late"])]:
        if q.empty:continue
        d=q.delta
        ms.append(dict(group=g,pressure=pr,period=period,n=len(q),low_mean=q.lowret.mean(),high_mean=q.highret.mean(),delta=d.mean(),median=d.median(),positive=int((d>0).sum()),trim3=np.sort(d.to_numpy())[:-3].mean() if len(d)>3 else None))
MS=pd.DataFrame(ms);MS.to_csv(OUT/"lowvol_match_summary.csv",index=False)
# Use the archived actual V306 reset rounds when date + exact stock targets match; overlapping, never call independent.
r=pd.read_csv(ROOT.parent.parent/"Stragety/Impulse/V306_rounds.csv",dtype={"start":str})
t=pd.read_csv(ROOT.parent.parent/"Stragety/Impulse/V305_rounds.csv",dtype={"start":str})
j=r[(r["mode"]=="jump")&(r.qualified==1)].merge(t[(t["kind"]=="reset")&(t["mode"]=="jump")],on="start",suffixes=("_306","_305"))
j["day"]=pd.to_datetime(j.start).dt.strftime("%Y-%m-%d")
orig=F[F.group=="original"];w=j.merge(orig,on="day")
w["same_targets"]=[set(a.split())==set(b.split()) for a,b in zip(w.targets,w.picks)]
w["actual"]=w.pct/100
w[["day","same_targets","volume_ratio","volume","actual"]].to_csv(OUT/"lowvol_v306_overlap.csv",index=False)
print("main low volume strict")
print(S[(S.pressure=="strict")&(S.period=="main")].to_string(index=False,float_format=lambda x:f"{x*100:.3f}"))
print("original and external splits",S[(S.group.isin(["original","external"]))&(S.pressure=="strict")].to_string(index=False,float_format=lambda x:f"{x*100:.3f}"))
print("matches",len(pairs),"unmatched",len(unmatched));print(MS[(MS.pressure=="strict")&(MS.period=="main")].to_string(index=False,float_format=lambda x:f"{x*100:.3f}"))
print("matched V306 verified",w.same_targets.sum(),"/",len(w));print(w[w.same_targets].groupby("volume").actual.agg(["count","mean","median"]).to_string())

