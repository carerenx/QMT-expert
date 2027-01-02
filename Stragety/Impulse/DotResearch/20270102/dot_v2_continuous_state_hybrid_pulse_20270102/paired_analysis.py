"""Matched block inference of continuous state hybrid against same-calendar assets."""
from pathlib import Path
import argparse
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 R=pd.read_csv(o/"event_paths.csv");assert R.settled.all();D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 K=["date","mode","gate","capital","scenario","cost"];P=R.pivot(index=K,columns="policy",values="ret").dropna().reset_index();S=[]
 for k,w in P.groupby(K[2:]):
  for period,g in [("all",w),("2024+",w[w.date>="2024-01-01"]),("pre2024",w[w.date<"2024-01-01"])]:
   if not len(g):continue
   for asset,control in [("hybrid","stock"),("ETF","stock"),("hybrid","ETF")]:
    x=np.log1p(g[asset])-np.log1p(g[control]);n=len(x);bl=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x.to_numpy())).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
    S.append(dict(**dict(zip(K[2:],k)),period=period,asset=asset,control=control,dates=n,relative_log_mean=x.mean(),relative_trim3=np.sort(x.to_numpy())[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),control_net=np.prod(1+g[control])-1,asset_net=np.prod(1+g[asset])-1,asset_abs_trim3=np.prod(1+np.sort(g[asset].to_numpy())[:-3])-1 if n>3 else np.nan,control_abs_trim3=np.prod(1+np.sort(g[control].to_numpy())[:-3])-1 if n>3 else np.nan))
 S=pd.DataFrame(S);P.to_csv(o/"paired.csv",index=False);S.to_csv(o/"paired_summary.csv",index=False);print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()

