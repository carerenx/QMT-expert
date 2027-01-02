"""Matched original stock vs ETF direct inference after frozen 415 replay."""
from pathlib import Path
import argparse,json
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 P=pd.read_csv(o/"paired.csv");P=P[P.settled_etf&P.confirm_match].copy();P["delta"]=P.etf-P.stock;P["scaled_delta"]=P.etf_scaled-P.stock_scaled
 S=[]
 for k,w in P.groupby(["mode","gate","capital","scenario","cost"]):
  for period,g in [("all",w),("2024+",w[w.date>="2024-01-01"]),("2026",w[w.date>="2026-01-01"])]:
   if not len(g):continue
   x=g.delta.to_numpy();n=len(x);b=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=b[rng.integers(0,len(b),(10000,len(b)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(mode=k[0],gate=k[1],capital=k[2],scenario=k[3],cost=k[4],period=period,dates=n,stock=g.stock.mean(),etf=g.etf.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),scaled_delta=g.scaled_delta.mean(),dd_delta=(g.dd-g.marked_dd).mean(),exposure_delta=(g.exposure_days_etf-g.exposure_days_stock).mean(),fee_saving=(g.fee_total-g.fees).mean()))
 S=pd.DataFrame(S);S.to_csv(o/"direct_summary.csv",index=False);print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period.isin(["all","2024+"]))].round(5).to_string(index=False))
if __name__=="__main__":main()

