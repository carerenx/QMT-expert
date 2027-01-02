"""Matched all-transition returns, actual state gate, equal-active random diagnostic."""
from pathlib import Path
import argparse
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();E=pd.read_csv(a.out/"event_returns.csv",dtype={"code":str});E=E[E.flat];rows=[]
 for k,w in E.groupby(["code","capital","pressure"]):
  z=w[w.scope=="all"]
  for scope in ("down_to_up","up_to_down"):
   v=w[w.scope==scope];x=z.merge(v,on=["date","state","code","capital","pressure"],suffixes=("_all","_gate"),validate="one_to_one")
   for period,g in [("all",x),("2024+",x[x.date>="2024-01-01"])]:
    if not len(g):continue
    ret=g.ret_all.to_numpy();n=len(g);active=int(g.entered_gate.sum());rng=np.random.default_rng(20270102);sim=np.array([ret[rng.choice(n,active,replace=False)].sum()/n for _ in range(10000)]);d=g.ret_gate.to_numpy()-ret
    rows.append(dict(code=k[0],capital=k[1],pressure=k[2],scope=scope,period=period,events=n,entered=active,baseline=ret.mean(),gate=g.ret_gate.mean(),delta=d.mean(),same_active=sim.mean(),random_lo=np.quantile(sim,.025),random_hi=np.quantile(sim,.975),trim3=np.sort(d)[:-3].mean()))
 S=pd.DataFrame(rows);S.to_csv(a.out/"same_active.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()

