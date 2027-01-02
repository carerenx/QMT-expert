"""Study364: causal market-wide breadth thrust in an oversold state.
Trade only broad ETFs, real next-session 5m simulation; no broker."""
import argparse,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("verified",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def plan(adj,b,scope,code):
    r=np.log(adj["510300"]).diff()
    # Prior close cumulative breadth <=20%, then first price-positive session.
    stressed=b.b5.shift(1).le(.2)
    base=stressed&r.gt(0)&b.b1.notna()&b.b5.notna()&b.n1.ge(1000)&b.n5.ge(1000)
    labels=["cash"]*len(adj);target=[""]*len(adj);lock=-1;active=None;events=[]
    for i in range(len(adj)):
      if i>lock and bool(base.iloc[i]):
        lock=i+10;state="thrust" if b.b1.iloc[i]>=.8 else "weak_rebound"
        events.append(dict(date=adj.index[i],state=state,b1=b.b1.iloc[i],b5_prior=b.b5.iloc[i-1],scope=scope,code=code,entered=scope in ("all",state)))
        if scope in ("all",state):active=i
      if active is not None:
        if i>=active+5:active=None
        else:target[i]=code;labels[i]=events[-1]["state"]
    return pd.DataFrame(dict(state=labels,state_target=target,trend_target="",base_target="",valid=np.arange(len(adj))>=20),index=adj.index),pd.DataFrame(events)

def test():
    rng=np.random.default_rng(42);n=250;i=pd.date_range("2020-01-01",periods=n).strftime("%Y-%m-%d")
    a=pd.DataFrame({"510300":np.exp(np.cumsum(rng.normal(0,.02,n)))},index=i)
    b=pd.DataFrame(dict(b1=rng.random(n),b5=rng.random(n),n1=3000,n5=3000),index=i)
    for scope in ("all","thrust","weak_rebound"):
     s,_=plan(a,b,scope,"510500");pd.testing.assert_frame_equal(s.iloc[:200],plan(a.iloc[:200],b.iloc[:200],scope,"510500")[0])
     c=b.copy();c.iloc[200:]=0;pd.testing.assert_frame_equal(s.iloc[:200],plan(a,c,scope,"510500")[0].iloc[:200])
    print("SELF_TEST passed",flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);test();m=mod(a.loader);close,adj,bars,actions,quality,audit=m.load(a.root)
    raw=pd.read_csv(a.root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv")
    runs=[];orders=[];events=[];summary=[];evret=[];sensi=[]
    b=raw[raw.excluded_group==-1].set_index("date").reindex(adj.index);assert b.b1.notna().all()
    # Full market plus fixed leave-hash-group-out diagnostics; no trial choosing a subset.
    full,e=plan(adj,b,"all","510300")
    for k in (-1,0,1,2,3,4):
       z=raw[raw.excluded_group==k].set_index("date").reindex(adj.index)
       _,q=plan(adj,z,"all","510300")
       f=e.set_index("date").state;g=q.set_index("date").state
       u=f.index.union(g.index);sensi.append(dict(group=k,dates=len(q),thrust=int(q.state.eq("thrust").sum()),same_dates=len(f.index.intersection(g.index)),same_labels=int((f.reindex(u)==g.reindex(u)).sum()),union=len(u)))
    pd.DataFrame(sensi).to_csv(a.out/"breadth_sensitivity.csv",index=False)
    for c in ("510300","510500"):
      for scope in ("all","thrust","weak_rebound"):
       s,e=plan(adj,b,scope,c);events.append(e)
       for cap in (20000,30000,50000):
        for pressure in (False,True):
         r,o=m.simulate(close,s,bars,actions,quality,cap,"state",pressure,step=1)
         key=dict(code=c,scope=scope,capital=cap,pressure=pressure)
         for k,v in key.items():r[k]=v;o[k]=v
         runs.append(r);orders.append(o)
         for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
          if len(v):summary.append(dict(**key,period=pe,**m.stats(v)))
         for i,x in e.iterrows():
          nd=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99";v=r[(r.date>x.date)&(r.date<=nd)]
          if len(v):evret.append(dict(**key,date=x.date,state=x.state,entered=x.entered,ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
    P=pd.concat(runs);O=pd.concat(orders);E=pd.DataFrame(evret)
    assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
    P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False);pd.DataFrame(summary).to_csv(a.out/"summary.csv",index=False)
    rows=[]
    for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","state"]):
      for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
       if not len(v):continue
       z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=z[ix].mean(1)
       rows.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
    Q=pd.DataFrame(rows);Q.to_csv(a.out/"event_summary.csv",index=False);print(Q[(Q.capital==50000)&Q.pressure].round(4).to_string(index=False));print(pd.DataFrame(sensi).to_string(index=False))
    print("accounts",len(runs),"rows",len(P),"orders",len(O),"events",len(E),"not flat",int((~E.flat).sum()))
if __name__=="__main__":main()

