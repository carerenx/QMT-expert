"""Diagnostic, not strategy tuning: does synchrony add information beyond volatility and trend?"""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 spec=importlib.util.spec_from_file_location("verified",r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);_,adj,_,_,_,_=m.load(r);x=adj["510300"];ret=np.log(x).diff();vol=ret.rolling(20).std();data=pd.DataFrame(dict(trend60=x.pct_change(60).shift(5),vol20=vol.shift(5),vol_high=(vol>vol.shift(1).rolling(252,min_periods=252).median()).shift(5),shock=x.pct_change(5),block=np.arange(len(x))//60),index=x.index);data["trend_up"]=data.trend60>0;data["era"]=np.where(data.index>="2024-01-01","2024+","pre2024")
 e=pd.read_csv(o/"event_returns.csv");e=e[(e.scope=="all")&e.entered&e.flat&(e.capital==50000)&e.pressure].merge(data,left_on="date",right_index=True,validate="many_to_one")
 assert e.vol20.notna().all()
 e.to_csv(o/"state_confounders.csv",index=False)
 rows=[];rng=np.random.default_rng(20270102)
 for code,g in e.groupby("code"):
  for era,w in [("all",g),("pre2024",g[g.era=="pre2024"]),("2024+",g[g.era=="2024+"])]:
   x=w[w.state=="high"];y=w[w.state=="low"]
   if not len(x) or not len(y):continue
   blocks=w.block.unique();B=[]
   for b in blocks:
    z=w[w.block==b];h=z[z.state=="high"].ret;l=z[z.state=="low"].ret;B.append([h.sum(),len(h),l.sum(),len(l)])
   z=np.array(B);ix=rng.integers(0,len(z),(10000,len(z)));q=z[ix].sum(1);q=q[(q[:,1]>0)&(q[:,3]>0)];d=q[:,0]/q[:,1]-q[:,2]/q[:,3]
   rows.append(dict(code=code,era=era,high_n=len(x),low_n=len(y),high=x.ret.mean(),low=y.ret.mean(),delta=x.ret.mean()-y.ret.mean(),lo=np.quantile(d,.025),hi=np.quantile(d,.975),high_shock=x.shock.mean(),low_shock=y.shock.mean(),high_up=x.trend_up.mean(),low_up=y.trend_up.mean(),high_vol=x.vol20.mean(),low_vol=y.vol20.mean()))
 V=pd.DataFrame(rows);V.to_csv(o/"state_contrast.csv",index=False);print(V.round(5).to_string(index=False))
 # Deterministic nearest shock magnitude within era, trend sign, vol high/low;
 # matching uses only observed pre-signal features, no future return.
 matches=[]
 for code,g in e.groupby("code"):
  for k,v in g.groupby(["era","trend_up","vol_high"]):
   h=v[v.state=="high"];l=v[v.state=="low"];pairs=[]
   for a0 in h.itertuples():
    for b0 in l.itertuples():pairs.append((abs(a0.shock-b0.shock),a0.date,b0.date,a0.ret,b0.ret))
   seenA=set();seenB=set()
   for dist,ad,bd,ar,br in sorted(pairs):
    if ad in seenA or bd in seenB:continue
    seenA.add(ad);seenB.add(bd);matches.append(dict(code=code,era=k[0],trend_up=k[1],vol_high=k[2],high_date=ad,low_date=bd,shock_difference=dist,high_ret=ar,low_ret=br,delta=ar-br))
 M=pd.DataFrame(matches);M.to_csv(o/"confounder_matched.csv",index=False);print(M.groupby("code").delta.agg(["count","mean","median"]).to_string())
if __name__=="__main__":main()
