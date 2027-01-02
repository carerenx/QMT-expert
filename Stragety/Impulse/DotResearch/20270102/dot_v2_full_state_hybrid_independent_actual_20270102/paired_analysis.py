"""Matched continuous state-hybrid return differences on exact calendar and novel subset."""
from pathlib import Path
import argparse
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 R=pd.read_csv(o/"event_paths.csv");D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 K=["date","mode","state","gate","capital","scenario","cost","eligible","novel"];F=R.pivot(index=K,columns="policy",values="ret").reset_index();S=[]
 for key,w in F.groupby(["gate","capital","scenario","cost"]):
  for cohort,g,pols in [("matched",w[w.eligible],("stock_matched_calendar","ETF_matched_calendar","hybrid_matched_calendar")),("novel",w[w.novel],("stock_novel_only","ETF_novel_only","hybrid_novel_only"))]:
   for period,v in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
    if not len(v):continue
    for mode,z in [("all",v),*list(v.groupby("mode"))]:
     for aa,bb in [(pols[1],pols[0]),(pols[2],pols[0]),(pols[2],pols[1])]:
      d=(np.log1p(z[aa])-np.log1p(z[bb])).to_numpy();n=len(d);B=pd.DataFrame(dict(block=[di[x]//60 for x in z.date],x=d)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);b=B[rng.integers(0,len(B),(10000,len(B)))].sum(1);b=b[:,0]/b[:,1]
      S.append(dict(gate=key[0],capital=key[1],scenario=key[2],cost=key[3],cohort=cohort,period=period,mode=mode,dates=n,asset=aa,control=bb,asset_net=np.prod(1+z[aa])-1,control_net=np.prod(1+z[bb])-1,delta_log_mean=d.mean(),relative_trim3=np.sort(d)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975),abs_trim3=np.prod(1+np.sort(z[aa].to_numpy())[:-3])-1 if n>3 else np.nan))
 S=pd.DataFrame(S);F.to_csv(o/"paired.csv",index=False);S.to_csv(o/"paired_summary.csv",index=False);print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period=="all")&(S["mode"]=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()

