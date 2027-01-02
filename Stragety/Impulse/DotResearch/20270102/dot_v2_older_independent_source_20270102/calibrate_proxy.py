"""Calibrate daily-open proxy vs known 2020+ actual 5m replay on identical
shock dates, and report older-period crash vs non-crash year sensitivity."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 parent=a.out.parent;m=mod(parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","base");s=mod(parent/"dot_v2_standardized_shock_repair_20270102"/"strategy.py","shock");x=mod(parent/"dot_v2_shock_cross_instrument_20270102"/"strategy.py","cross");o=mod(a.out/"daily_proxy.py","old")
 close,adj,mat,act,quality,audit=m.load(a.root)
 for c in ("510210","159915"):
    cl,b,ac,q,au=x.load_extra(a.root,c,m.GRID);close[c]=cl;mat[c]=b;act[c]=ac;quality[c]=q
 codes=("510300","510500","510210","159915");data={}
 for c in codes:
    data[c]=pd.DataFrame(dict(open=mat[c][:,0,0],close=close[c],volume=np.where(quality[c],mat[c][:,:,4].sum(1),0)),index=close.index)
 results=[]
 for policy in ("immediate300","repair300"):
    sig,e=s.plan(adj,policy,"all")
    for c in codes:
      r,orders=o.sim(data,sig,act,c,50000,.0015)
      for i,v in e.iterrows():
        nd=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99";g=r[(r.date>v.date)&(r.date<=nd)]
        if len(g):results.append(dict(policy=policy,code=c,date=v.date,trend=v.trend,proxy=float(np.prod(1+g.ret)-1)))
 P=pd.DataFrame(results)
 A=pd.read_csv(parent/"dot_v2_shock_cross_instrument_20270102"/"event_returns.csv",dtype={"code":str})
 A=A[(A.capital==50000)&A.pressure].rename(columns={"ret":"actual"})
 V=P.merge(A[["policy","code","date","trend","actual"]],on=["policy","code","date","trend"],validate="one_to_one");assert len(V)==len(P)==256
 V.to_csv(a.out/"proxy_calibration.csv",index=False)
 E=pd.read_csv(a.out/"event_returns.csv",dtype={"code":str});E=E[(E.capital==50000)&(E.impact==.0015)&E.flat]
 rows=[]
 for policy,g in V.groupby("policy"):
    w=g.groupby(["date","trend"])[["proxy","actual"]].mean().reset_index()
    for mode in ("proxy","actual"):
        up=w[w.trend=="uptrend"][mode];dn=w[w.trend=="downtrend"][mode]
        rows.append(dict(period="2020+ overlap",policy=policy,mode=mode,up=len(up),down=len(dn),up_mean=up.mean(),down_mean=dn.mean(),difference=up.mean()-dn.mean(),event_corr=w.proxy.corr(w.actual)))
 for policy,g in E.groupby("policy"):
    w=g.groupby(["date","trend"]).ret.mean().reset_index()
    for period,v in [("2015-2019",w),("2015",w[w.date<"2016"]),("2016-2019",w[w.date>="2016"])]:
        up=v[v.trend=="uptrend"].ret;dn=v[v.trend=="downtrend"].ret
        rows.append(dict(period=period,policy=policy,mode="proxy",up=len(up),down=len(dn),up_mean=up.mean(),down_mean=dn.mean(),difference=up.mean()-dn.mean(),event_corr=np.nan))
 S=pd.DataFrame(rows);S.to_csv(a.out/"proxy_period_diagnostic.csv",index=False);print(S.round(5).to_string(index=False))
if __name__=="__main__":main()

