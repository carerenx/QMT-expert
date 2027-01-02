"""Correlated ETF event diagnostics: do not count 4 instruments as independent dates."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
p=Path(sys.argv[1]);E=pd.read_csv(p/"event_returns.csv");out=[]
for (cap,pressure,policy),g in E.groupby(["capital","pressure","policy"]):
    v=g.pivot(index=["date","trend"],columns="code",values="ret").reset_index()
    assert len(v)==32 and v.notna().all().all()
    codes=[c for c in v.columns if c not in ("date","trend")]
    w=v[codes].mean(axis=1).to_numpy();up=v.trend.eq("uptrend").to_numpy()
    rng=np.random.default_rng(20270102);n=len(w);ix=((rng.integers(0,n,size=(20000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(20000,-1)[:,:n]
    x=w[ix];u=up[ix];valid=(u.sum(1)>0)&(u.sum(1)<n);x=x[valid];u=u[valid]
    b=(x*u).sum(1)/u.sum(1)-(x*~u).sum(1)/(~u).sum(1)
    corr=v[codes].corr().to_numpy();corrmean=(corr.sum()-len(codes))/(len(codes)*(len(codes)-1))
    out.append(dict(capital=cap,pressure=pressure,policy=policy,dates=n,up=int(up.sum()),down=int((~up).sum()),up_mean=w[up].mean(),down_mean=w[~up].mean(),difference=w[up].mean()-w[~up].mean(),lo=np.quantile(b,.025),hi=np.quantile(b,.975),up_trim3=np.sort(w[up])[:-3].mean(),mean_correlation=corrmean,all_positive=int((v[codes]>0).all(axis=1).sum())))
S=pd.DataFrame(out);S.to_csv(p/"correlated_date_diagnostic.csv",index=False);print(S[(S.capital==50000)&S.pressure].round(5).to_string(index=False))

