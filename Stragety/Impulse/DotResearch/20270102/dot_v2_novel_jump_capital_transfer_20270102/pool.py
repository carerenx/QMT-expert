"""Disjoint novel jump event pools, pooled matched cost/capital controls."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 P=pd.read_csv(o/"paired.csv");Q=pd.read_csv(r/"dot_v2_novel_large_jump_etf_validation_20270102"/"paired.csv");assert not set(P.date)&set(Q.date);R=pd.concat([P,Q],ignore_index=True);R["cohort"]=R.cohort.replace("novel_isolated_mid","isolated_mid")
 D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 S=[]
 for k,w in R.groupby(["gate","capital","scenario","cost"]):
  # Require all requested disjoint cohorts for pooled multi-cap inference; 20k only mid.
  for cohort,g in [("all_available",w),*list(w.groupby("cohort"))]:
   for period,v in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
    if not len(v):continue
    x=v.delta.to_numpy();n=len(x);assert v.date.nunique()==n
    bl=pd.DataFrame(dict(block=[di[d]//60 for d in v.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
    S.append(dict(gate=k[0],capital=k[1],scenario=k[2],cost=k[3],cohort=cohort,period=period,dates=n,stock=v.stock.mean(),etf=v.etf.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),scaled_delta=v.scaled_delta.mean(),exposure_delta=v.exposure_delta.mean(),fee_saving=v.fee_saving.mean(),dd_delta=v.dd_delta.mean(),etf_absolute_trim3=np.sort(v.etf.to_numpy())[:-3].mean() if n>3 else np.nan,positive=int((x>0).sum())))
 S=pd.DataFrame(S);R.to_csv(o/"pooled.csv",index=False);S.to_csv(o/"pooled_summary.csv",index=False);print(S[(S.scenario=="joint")&(S.period=="all")&(S.cohort=="all_available")].round(5).to_string(index=False));print(S[(S.scenario=="joint")&(S.period=="all")&(S.cohort=="isolated_mid")&(S.gate=="regular")].round(5).to_string(index=False))
if __name__=="__main__":main()

