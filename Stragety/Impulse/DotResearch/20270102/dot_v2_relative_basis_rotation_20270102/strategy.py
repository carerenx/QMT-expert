"""Relative futures-basis state, trade only broad equity ETFs.
Actual 5-minute ETF simulation; no futures, options or broker trades."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("verified",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def signal(f,policy,offset):
    # Point-in-time relative basis percentiles; today's official CFFEX close
    # only usable for following session; threshold history excludes today.
    gap=f.IC_basis30-f.IF_basis30
    observed=gap.dropna()
    lo=observed.rolling(252,min_periods=252).quantile(.2).shift(1).reindex(gap.index)
    hi=observed.rolling(252,min_periods=252).quantile(.8).shift(1).reindex(gap.index)
    valid=gap.notna()&lo.notna()&hi.notna()
    state=np.select([gap<lo,gap>hi],["small_discount","small_premium"],default="neutral")
    labels=pd.Series(state,index=f.index);labels.loc[~valid]="unavailable"
    target=pd.Series("",index=f.index)
    if policy=="contrarian":
        target.loc[labels.eq("small_discount")]="510500";target.loc[labels.eq("small_premium")]="510300"
    elif policy=="continuation":
        target.loc[labels.eq("small_discount")]="510300";target.loc[labels.eq("small_premium")]="510500"
    elif policy in ("same300","same500"):
        target.loc[labels.isin(["small_discount","small_premium"])]=("510300" if policy=="same300" else "510500")
    else:raise ValueError(policy)
    # Keep targets frozen between non-overlapping 5-day decision clocks, two
    # fixed offsets. Missing state = cash, transparent.
    start=np.flatnonzero(valid.to_numpy())[0]
    out=pd.Series("",index=f.index);prev=""
    for i in range(len(out)):
        if i>=start+offset and (i-start-offset)%5==0:prev=target.iloc[i]
        out.iloc[i]=prev
    return pd.DataFrame(dict(state=labels,state_target=out,trend_target="",base_target="",valid=valid,gap=gap,lo=lo,hi=hi),index=f.index)
def test():
 rng=np.random.default_rng(24);d=pd.DataFrame({"IC_basis30":rng.normal(-.01,.02,500),"IF_basis30":rng.normal(-.005,.02,500)})
 for po in ("contrarian","continuation","same300","same500"):
    a=signal(d,po,0);pd.testing.assert_frame_equal(a.iloc[:400],signal(d.iloc[:400],po,0))
    m=d.copy();m.iloc[400:]*=10;pd.testing.assert_frame_equal(a.iloc[:400],signal(m,po,0).iloc[:400])
 print("SELF_TEST passed",flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True);test()
 m=mod(a.loader);cl,adj,bars,act,quality,audit=m.load(a.root)
 f=pd.read_csv(a.root/"dot_cffex_full_feature_20270102"/"full_features.csv").set_index("date").reindex(cl.index)
 R=[];O=[];sumrows=[];signalrows=[];paired=[]
 for offset in (0,2):
  for po in ("contrarian","continuation","same300","same500"):
   s=signal(f,po,offset);ss=s.copy();ss["policy"]=po;ss["offset"]=offset;signalrows.append(ss)
   for cap in (20000,30000,50000):
    for pressure in (False,True):
     r,o=m.simulate(cl,s,bars,act,quality,cap,"state",pressure,step=1)
     key=dict(offset=offset,policy=po,capital=cap,pressure=pressure)
     for k,v in key.items():r[k]=v;o[k]=v
     R.append(r);O.append(o)
     for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
      if len(v):sumrows.append(dict(**key,period=pe,**m.stats(v)))
 P=pd.concat(R);O=pd.concat(O)
 assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);pd.concat(signalrows).to_csv(a.out/"signals.csv");S=pd.DataFrame(sumrows);S.to_csv(a.out/"summary.csv",index=False)
 for k,g in P.groupby(["offset","capital","pressure"]):
    z=g.pivot(index="date",columns="policy",values="ret")
    for ctrl in ("continuation","same300","same500"):
     for pe,v in [("all",z),("2024+",z[z.index>="2024-01-01"]),("late2026",z[z.index>="2026-08-07"])]:
      rr=(np.log1p(v.contrarian)-np.log1p(v[ctrl])).groupby(v.index.str[:7]).sum().to_numpy();n=len(rr)
      rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=rr[ix].sum(1)
      paired.append(dict(offset=k[0],capital=k[1],pressure=k[2],control=ctrl,period=pe,months=n,log_alpha=rr.sum(),trim3=np.sort(rr)[:-3].sum(),lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 Q=pd.DataFrame(paired);Q.to_csv(a.out/"paired.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period.isin(["all","2024+","late2026"]))].round(4).to_string(index=False));print(Q[(Q.capital==50000)&Q.pressure&(Q.period=="all")].round(4).to_string(index=False));print("accounts",len(R),"rows",len(P),"orders",len(O))
if __name__=="__main__":main()


