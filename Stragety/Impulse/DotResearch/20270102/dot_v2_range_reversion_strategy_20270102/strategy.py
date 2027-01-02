"""Offline range-bound mean-reversion ETF strategy. Research only."""
import argparse, importlib.util
from pathlib import Path
import numpy as np,pandas as pd

def loader(path):
    spec=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def plan(adj,scope,exit_policy,code):
    log=np.log(adj[code]);r=log.diff()
    # Efficiency ratio measures directional travel vs path length, using data
    # before the current shock. The 0.2 threshold is fixed, not optimized.
    efficiency=(log.diff(60).abs()/r.abs().rolling(60).sum()).shift(1)
    mean=log.rolling(20).mean().shift(1);std=log.rolling(20).std().shift(1)
    dev=(log-mean)/std
    signal=dev.le(-2)&dev.shift(1).gt(-2)&efficiency.notna()
    target=[""]*len(adj);labels=["cash"]*len(adj);lock=-1;active=None;events=[]
    for i in range(len(adj)):
        if i>lock and bool(signal.iloc[i]):
            lock=i+6
            rng=efficiency.iloc[i]<.2
            st="range" if rng else "directional"
            events.append(dict(date=adj.index[i],code=code,scope=scope,exit_policy=exit_policy,state=st,efficiency=efficiency.iloc[i],deviation=dev.iloc[i],entered=scope in ("all",st),exit_signal=""))
            if scope in ("all",st):active=i
        if active is not None:
            if i>=active+5 or (i>active and exit_policy=="mean" and dev.iloc[i]>=0):
                events[-1]["exit_signal"]=adj.index[i];active=None
            else:target[i]=code;labels[i]=events[-1]["state"]
    return pd.DataFrame(dict(state=labels,state_target=target,trend_target="",base_target="",valid=np.arange(len(adj))>=61),index=adj.index),pd.DataFrame(events)

def test():
    rng=np.random.default_rng(5);a=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.02,(500,2)),axis=0)),columns=["510300","510500"],index=pd.date_range("2020-01-01",periods=500).strftime("%Y-%m-%d"))
    for sc in ("range","all","directional"):
      for ep in ("fixed","mean"):
        for c in a:
          s,_=plan(a,sc,ep,c);pd.testing.assert_frame_equal(s.iloc[:350],plan(a.iloc[:350],sc,ep,c)[0])
          b=a.copy();b.iloc[350:]*=30;pd.testing.assert_frame_equal(s.iloc[:350],plan(b,sc,ep,c)[0].iloc[:350])
    print("SELF_TEST passed",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);test();m=loader(a.loader);close,adj,bars,actions,quality,audit=m.load(a.root)
    rows=[];orders=[];events=[];summ=[];event_p=[]
    for code in ("510300","510500"):
      for scope in ("all","range","directional"):
       for ep in ("fixed","mean"):
        s,e=plan(adj,scope,ep,code);events.append(e)
        for cap in (20000,30000,50000):
          for pressure in (False,True):
            r,o=m.simulate(close,s,bars,actions,quality,cap,"state",pressure,step=1)
            key=dict(code=code,scope=scope,exit_policy=ep,capital=cap,pressure=pressure)
            for k,v in key.items():r[k]=v;o[k]=v
            rows.append(r);orders.append(o)
            for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
             if len(v):summ.append(dict(**key,period=pe,**m.stats(v)))
            for i,ev in e.iterrows():
              nextdate=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99"
              v=r[(r.date>ev.date)&(r.date<=nextdate)]
              if len(v):event_p.append(dict(**key,date=ev.date,state=ev.state,entered=ev.entered,ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
    P=pd.concat(rows);O=pd.concat(orders);E=pd.DataFrame(event_p)
    assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
    P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False)
    T=[]
    for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","exit_policy","state"]):
        for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
            if not len(v):continue
            x=np.log1p(v.ret.to_numpy());n=len(x);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=x[ix].mean(1)
            T.append(dict(code=k[0],capital=k[1],pressure=k[2],exit_policy=k[3],state=k[4],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim_best3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
    t=pd.DataFrame(T);t.to_csv(a.out/"event_summary.csv",index=False);pd.DataFrame(summ).to_csv(a.out/"summary.csv",index=False)
    print(t[(t.capital==50000)&t.pressure&(t.period=="all")].round(4).to_string(index=False))
    print("accounts",len(rows),"days",len(P),"orders",len(O),"event intervals",len(E),"not flat",int((~E.flat).sum()),flush=True)
if __name__=="__main__":main()


