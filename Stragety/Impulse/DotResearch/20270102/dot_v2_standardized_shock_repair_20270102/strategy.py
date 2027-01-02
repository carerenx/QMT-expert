"""Offline short shock and repair state strategy (one ETF, no broker).
The adjacent Study 357 module supplies actual 5-minute execution and price loader."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd

def module(path):
    s=importlib.util.spec_from_file_location("etf_execution",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def plan(adj,policy,scope="all"):
    l=np.log(adj);r=l.diff();r3=l.diff(3);vol=r.rolling(20).std().shift(3)
    z=r3["510300"]/(np.sqrt(3)*vol["510300"])
    breadth=(r3<0).sum(axis=1)
    trend=l["510300"].diff(60).shift(3)
    eligible=z.le(-2)&breadth.ge(2)&vol["510300"].gt(0)
    # Detect only the first qualifying signal after 10 sessions, regardless of
    # whether the chosen policy trades. Independent episode calendar.
    event_id=-1;lock=-1;target=[""]*len(adj);labels=["cash"]*len(adj);records=[]
    current=None; entry=None; expiry=None
    for i in range(len(adj)):
        if i>=60 and i>lock and bool(eligible.iloc[i]):
            event_id+=1;lock=i+10;current=i;entry=None;expiry=None
            cls="uptrend" if trend.iloc[i]>0 else "downtrend"
            code="510500" if policy.endswith("500") else "510300"
            records.append(dict(event=event_id,date=adj.index[i],z=float(z.iloc[i]),breadth=int(breadth.iloc[i]),trend=cls,entry_signal="",exit_signal="",code=code,confirm=False))
            if scope!="all" and scope!=cls:current=None
            elif policy.startswith("immediate"):
                entry=i;expiry=i+5;records[-1]["entry_signal"]=adj.index[i]
        # Confirmation uses only the current close and must occur 1..3
        # sessions after the shock. A broad reversal requires 2 ETFs up.
        if current is not None and entry is None:
            if i-current>3:current=None
            elif i>current and r["510300"].iloc[i]>0 and (r.iloc[i]>0).sum()>=2:
                entry=i;expiry=i+5;records[-1]["entry_signal"]=adj.index[i];records[-1]["confirm"]=True
        if entry is not None and i<expiry and i>=entry:
            target[i]=records[-1]["code"];labels[i]=records[-1]["trend"]+"_repair" if records[-1]["confirm"] else records[-1]["trend"]+"_shock"
        elif expiry is not None and i==expiry:
            records[-1]["exit_signal"]=adj.index[i]
            entry=None;expiry=None;current=None
    out=pd.DataFrame(dict(state=labels,state_target=target,trend_target="",base_target="",valid=np.arange(len(adj))>=60),index=adj.index)
    return out,pd.DataFrame(records)

def test():
    rng=np.random.default_rng(15);dates=pd.date_range("2020-01-01",periods=500).strftime("%Y-%m-%d")
    adj=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.025,(500,3)),axis=0)),columns=["510050","510300","510500"],index=dates)
    for p in ("immediate300","repair300","immediate500","repair500"):
      a,_=plan(adj,p);b,_=plan(adj.iloc[:400],p)
      pd.testing.assert_frame_equal(a.iloc[:400],b)
      c=adj.copy();c.iloc[400:]*=10;pd.testing.assert_frame_equal(a.iloc[:400],plan(c,p)[0].iloc[:400])
    print("SELF_TEST passed",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);test();m=module(a.loader)
    close,adj,bars,actions,quality,audit=m.load(a.root)
    rr=[];oo=[];ee=[];summary=[];paired=[]
    for scope in ("all","uptrend","downtrend"):
      for policy in ("immediate300","repair300","immediate500","repair500"):
        s,e=plan(adj,policy,scope);e["policy"]=policy;e["scope"]=scope;ee.append(e)
        for cap in (20000,30000,50000):
          for pressure in (False,True):
            r,o=m.simulate(close,s,bars,actions,quality,cap,"state",pressure,step=1)
            key=dict(scope=scope,policy=policy,capital=cap,pressure=pressure)
            for k,v in key.items():r[k]=v;o[k]=v
            rr.append(r);oo.append(o)
            ncomplete=int(e.exit_signal.ne("").sum())
            for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
                if len(v):summary.append(dict(**key,period=pe,complete_events=ncomplete,**m.stats(v)))
    P=pd.concat(rr,ignore_index=True);P.to_csv(a.out/"daily.csv",index=False);pd.concat(oo).to_csv(a.out/"orders.csv",index=False);pd.concat(ee).to_csv(a.out/"events.csv",index=False)
    for key,g in P.groupby(["scope","capital","pressure"]):
      v=g.pivot(index="date",columns="policy",values="ret")
      for c in ("300","500"):
       for pe,z in [("all",v),("2024+",v[v.index>="2024-01-01"]),("late2026",v[v.index>="2026-08-07"])]:
        q=(np.log1p(z["repair"+c])-np.log1p(z["immediate"+c])).groupby(z.index.str[:7]).sum().to_numpy()
        n=len(q);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=q[ix].sum(1)
        paired.append(dict(scope=key[0],capital=key[1],pressure=key[2],code=c,period=pe,months=n,log_alpha=q.sum(),trim_best3=np.sort(q)[:-3].sum(),lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
    pd.DataFrame(paired).to_csv(a.out/"paired.csv",index=False)
    S=pd.DataFrame(summary);S.to_csv(a.out/"summary.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period.isin(["all","2024+","late2026"]))].round(4).to_string(index=False))
if __name__=="__main__":main()

