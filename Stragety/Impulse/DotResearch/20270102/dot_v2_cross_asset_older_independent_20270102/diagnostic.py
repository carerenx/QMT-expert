"""Date-level independent-period flight-vs-mixed contrast, not a portfolio."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
p=Path(sys.argv[1])
e=pd.read_csv(p/"event_returns.csv",dtype={"code":str});e=e[(e.capital==50000)&(e.impact==.0015)&e.flat]
q=pd.read_csv(p/"proxy_calibration.csv",dtype={"code":str})
old=e.groupby(["date","state"]).ret.mean().rename("ret").reset_index();old["period"]="older"
new=q.groupby(["date","state"])[["proxy","actual"]].mean().reset_index();new["period"]="recent"
groups=[("older_proxy",old),("recent_proxy",new.rename(columns={"proxy":"ret"})),("recent_actual",new.rename(columns={"actual":"ret"})),("combined_proxy",pd.concat([old,new.rename(columns={"proxy":"ret"})])),("combined_actual_older_proxy",pd.concat([old,new.rename(columns={"actual":"ret"})]))]
out=[]
for name,x in groups:
    x=x[x.state.isin(["flight","mixed"])].sort_values("date")
    w=x.ret.to_numpy();u=x.state.eq("flight").to_numpy()
    assert u.any() and (~u).any()
    rng=np.random.default_rng(20270102);parts=[]
    for _,g in x.groupby("period",sort=False):
        z=g.ret.to_numpy();f=g.state.eq("flight").to_numpy();n=len(z)
        ix=((rng.integers(0,n,size=(20000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(20000,-1)[:,:n]
        parts.append((z[ix],f[ix]))
    z=np.concatenate([a for a,b in parts],axis=1);f=np.concatenate([b for a,b in parts],axis=1);valid=(f.sum(1)>0)&(f.sum(1)<len(w))
    z=z[valid];f=f[valid];dist=(z*f).sum(1)/f.sum(1)-(z*~f).sum(1)/(~f).sum(1)
    out.append(dict(comparison=name,flight=int(u.sum()),mixed=int((~u).sum()),flight_mean=w[u].mean(),mixed_mean=w[~u].mean(),difference=w[u].mean()-w[~u].mean(),lo=np.quantile(dist,.025),hi=np.quantile(dist,.975),flight_trim3=np.sort(w[u])[:-3].mean()))
S=pd.DataFrame(out);S.to_csv(p/"date_level_contrast.csv",index=False);print(S.round(5).to_string(index=False))

