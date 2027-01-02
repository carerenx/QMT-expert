"""Compare screened daily proxy with actual minute on identical matched event dates."""
import argparse
from pathlib import Path
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 src=a.root/"dot_v2_pit_residual_dip_screen_20270102";out=a.out
 q=pd.read_csv(src/"paths.csv");q=q[(q.group==q.state_pool)&(q.capital==50000)&q.pressure&q.policy.isin(["resilience","high_vol"])]
 d=q.pivot(index=["date","group"],columns="policy",values="ret").reset_index();d["proxy_delta"]=d.resilience-d.high_vol
 t=pd.read_csv(src/"frozen_targets.csv");t=t[(t.group==t.state_pool)&t.policy.isin(["resilience","high_vol"])]
 m=pd.read_csv(out/"actual_targets.csv");x=t.merge(m,on=["date","group","policy"],suffixes=("_proxy","_actual"),validate="one_to_one")
 x["overlap"]=x.apply(lambda r:len(set(r.picks_proxy.split())&set(r.picks_actual.split())),axis=1)
 x[["date","group","policy","picks_proxy","picks_actual","overlap"]].to_csv(out/"target_overlap.csv",index=False)
 v=pd.read_csv(out/"paired.csv");v=v[(v.capital==50000)&(v.scenario=="joint")];v=v.merge(d,on=["date","group"],validate="many_to_one")
 v.to_csv(out/"paired_proxy.csv",index=False)
 r=[]
 for (gate,refill),g in v.groupby(["gate","refill"]):
    for name,s in [("all",g),("fresh",g[g.fresh]),("2024+",g[g.date>="2024-01-01"])]:
      if len(s):r.append(dict(gate=gate,refill=refill,period=name,n=len(s),proxy=s.proxy_delta.mean(),actual=s.delta.mean(),difference=(s.delta-s.proxy_delta).mean(),same_sign=(np.sign(s.delta)==np.sign(s.proxy_delta)).mean()))
 r=pd.DataFrame(r);r.to_csv(out/"proxy_comparison.csv",index=False)
 print(x.groupby("policy").overlap.agg(["size","mean","min"]));print(r.round(5).to_string(index=False))
if __name__=="__main__":main()
