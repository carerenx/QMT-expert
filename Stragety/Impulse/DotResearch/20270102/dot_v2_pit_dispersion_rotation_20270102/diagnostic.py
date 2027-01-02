"""Exposure-matched state rotation diagnostics, not new fills."""
from pathlib import Path
import sys
import pandas as pd,numpy as np
p=Path(sys.argv[1]);P=pd.read_csv(p/"paths.csv")
Q=P.pivot(index=["date","offset","state","capital","pressure"],columns="policy",values="ret").dropna().reset_index()
state=[]
for key,g in Q.groupby(["capital","pressure","offset"]):
 for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
  active=v.state.ne("low");n=len(v)
  if not n:continue
  for ctrl in ("momentum","reversal"):
   for typ,b in [("same_active",v[ctrl]*active),("fractional_exposure",v[ctrl]*active.mean())]:
    x=(v.state_strategy-b).to_numpy();rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=x[ix].mean(1)
    state.append(dict(capital=key[0],pressure=key[1],offset=key[2],period=pe,control=ctrl,type=typ,dates=n,active=int(active.sum()),state_mean=v.state_strategy.mean(),control_mean=b.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
S=pd.DataFrame(state);S.to_csv(p/"matched_summary.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(4).to_string(index=False))
T=Q.groupby(["capital","pressure","offset","state"])[["state_strategy","momentum","reversal"]].agg(["size","mean"]).reset_index();T.to_csv(p/"state_summary.csv",index=False)

