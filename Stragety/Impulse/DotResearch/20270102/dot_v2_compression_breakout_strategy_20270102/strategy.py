"""Offline range-to-trend breakout candidate. Study362; no brokerage."""
import argparse,importlib.util
from pathlib import Path
import numpy as np,pandas as pd

def load_module(path):
    s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def plan(adj,code,scope,exit_policy):
    l=np.log(adj[code]);r=l.diff()
    high=l.rolling(20).max().shift(1);mid=l.rolling(20).mean().shift(1)
    vol=r.rolling(20).std().shift(1)
    low_vol=vol<vol.rolling(252).median().shift(1)
    er=(l.diff(60).abs()/r.abs().rolling(60).sum()).shift(1)
    # Known before breakout, not a subsequent-volatility label.
    compress=(er<.2)&low_vol
    candidate=l.gt(high)&~l.shift(1).gt(high.shift(1))&vol.rolling(252).median().shift(1).notna()
    label=["cash"]*len(adj);target=[""]*len(adj);events=[];active=None;lock=-1
    for i in range(len(adj)):
      if i>lock and bool(candidate.iloc[i]):
        lock=i+11;st="compressed" if compress.iloc[i] else "other"
        entering=scope in ("all",st)
        events.append(dict(date=adj.index[i],scope=scope,code=code,exit_policy=exit_policy,state=st,er=er.iloc[i],prior_vol=vol.iloc[i],entered=entering,exit_signal=""))
        if entering:active=i
      if active is not None:
        if i>=active+10 or (i>active and exit_policy=="mean" and l.iloc[i]<mid.iloc[i]):
          events[-1]["exit_signal"]=adj.index[i];active=None
        else:target[i]=code;label[i]=events[-1]["state"]
    return pd.DataFrame(dict(state=label,state_target=target,trend_target="",base_target="",valid=vol.rolling(252).median().shift(1).notna()),index=adj.index),pd.DataFrame(events)

def self_test():
    rng=np.random.default_rng(16);n=650
    a=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.015,(n,2)),axis=0)),columns=["510300","510500"],index=pd.date_range("2020-01-01",periods=n).strftime("%Y-%m-%d"))
    for c in a:
      for scope in ("all","compressed","other"):
       for ep in ("mean","fixed"):
        s,_=plan(a,c,scope,ep);pd.testing.assert_frame_equal(s.iloc[:500],plan(a.iloc[:500],c,scope,ep)[0])
        b=a.copy();b.iloc[500:]*=30;pd.testing.assert_frame_equal(s.iloc[:500],plan(b,c,scope,ep)[0].iloc[:500])
    print("SELF_TEST passed",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);self_test();m=load_module(a.loader);close,adj,bars,actions,quality,audit=m.load(a.root)
    daily=[];orders=[];events=[];summ=[];evret=[]
    for c in ("510300","510500"):
     for scope in ("all","compressed","other"):
      for ep in ("fixed","mean"):
        s,e=plan(adj,c,scope,ep);events.append(e)
        for cap in (20000,30000,50000):
          for pressure in (False,True):
            r,o=m.simulate(close,s,bars,actions,quality,cap,"state",pressure,step=1)
            key=dict(code=c,scope=scope,exit_policy=ep,capital=cap,pressure=pressure)
            for k,v in key.items():r[k]=v;o[k]=v
            daily.append(r);orders.append(o)
            for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
                if len(v):summ.append(dict(**key,period=pe,**m.stats(v)))
            for i,x in e.iterrows():
                nd=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99";v=r[(r.date>x.date)&(r.date<=nd)]
                if len(v):evret.append(dict(**key,date=x.date,state=x.state,entered=x.entered,ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
    P=pd.concat(daily);O=pd.concat(orders);E=pd.DataFrame(evret)
    assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
    P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False);pd.DataFrame(summ).to_csv(a.out/"summary.csv",index=False)
    A=[]
    for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","exit_policy","state"]):
      for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
        if not len(v):continue
        z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=z[ix].mean(1)
        A.append(dict(code=k[0],capital=k[1],pressure=k[2],exit_policy=k[3],state=k[4],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim_best3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
    A=pd.DataFrame(A);A.to_csv(a.out/"event_summary.csv",index=False);print(A[(A.capital==50000)&A.pressure&(A.period=="all")].round(4).to_string(index=False))
    print("accounts",len(daily),"rows",len(P),"orders",len(O),"events",len(E),"not flat",int((~E.flat).sum()),flush=True)
if __name__=="__main__":main()

