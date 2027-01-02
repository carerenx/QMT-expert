"""Cross-asset risk-off classification and broad ETF recovery strategy.
Trade only equity ETF with actual five-minute simulation, defensive returns
are prior-close state indicators, not assumed executable positions.
"""
from pathlib import Path
import argparse,importlib.util,json
import numpy as np,pandas as pd
def module(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def adjusted_defensive(root):
    p=root/"dot_cross_asset_20270102";A=pd.read_csv(p/"actions.csv",dtype={"code":str});out={}
    for c in ("511010","511260","518880","159934"):
        rows=json.loads((p/(c+"_daily.json")).read_text())
        t=pd.DataFrame([[r[0],float(r[2])] for r in rows],columns=["date","close"]).set_index("date")
        assert t.index.is_unique and (t.close>0).all()
        act=A[A.code==c].set_index("date")
        assert act.index.is_unique
        cash=act.cash.reindex(t.index).fillna(0).to_numpy();split=act.split.reindex(t.index).fillna(1).to_numpy()
        cl=t.close.to_numpy();ref=(np.r_[cl[0],cl[:-1]]-cash)/split
        assert (ref>0).all()
        adj=np.cumprod(cl/ref);assert np.max(abs(np.log(adj[1:]/adj[:-1])))<.25
        out[c]=pd.Series(adj,index=t.index)
    return pd.DataFrame(out)
def plan(eq,defensive,scope,code):
    # Fixed 5-session equity shock of -3%. Classify defensive asset direction
    # as observed at same daily close. All four defensive instruments must
    # agree on direction to define a clean flight/squeeze state.
    r=eq["510300"].pct_change(5);d=defensive.pct_change(5)
    raw=r.le(-.03)&r.shift(1).gt(-.03)&d.notna().all(axis=1)
    labels=["cash"]*len(eq);target=[""]*len(eq);lock=-1;active=None;events=[]
    for i in range(len(eq)):
      if i>lock and bool(raw.iloc[i]):
        lock=i+10
        x=d.iloc[i];state="flight" if (x>0).all() else "squeeze" if (x<0).all() else "mixed"
        events.append(dict(date=eq.index[i],state=state,eq5=r.iloc[i],bond_a=x["511010"],bond_b=x["511260"],gold_a=x["518880"],gold_b=x["159934"],scope=scope,code=code,entered=scope in ("all",state)))
        if scope in ("all",state):active=i
      if active is not None:
        if i>=active+5:active=None
        else:target[i]=code;labels[i]=events[-1]["state"]
    return pd.DataFrame(dict(state=labels,state_target=target,trend_target="",base_target="",valid=np.arange(len(eq))>=20),index=eq.index),pd.DataFrame(events)
def self_test():
    rng=np.random.default_rng(20270102);n=300;i=pd.date_range("2020-01-01",periods=n).strftime("%Y-%m-%d")
    e=pd.DataFrame({"510300":np.exp(np.cumsum(rng.normal(0,.02,n)))},index=i)
    d=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.02,(n,4)),axis=0)),columns=["511010","511260","518880","159934"],index=i)
    x,_=plan(e,d,"all","510300")
    pd.testing.assert_frame_equal(x.iloc[:250],plan(e.iloc[:250],d.iloc[:250],"all","510300")[0])
    d.iloc[250:]*=100;pd.testing.assert_frame_equal(x.iloc[:250],plan(e,d,"all","510300")[0].iloc[:250])
    print("SELF_TEST passed",flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
 a.out.mkdir(exist_ok=True,parents=True);self_test();m=module(a.loader);c,adj,bars,act,quality,audit=m.load(a.root)
 d=adjusted_defensive(a.root).reindex(adj.index);assert d.notna().all().all()
 rows=[];orders=[];events=[];summary=[];returns=[]
 for code in ("510300","510500"):
  for scope in ("all","flight","squeeze","mixed"):
    sig,ev=plan(adj,d,scope,code);events.append(ev)
    for cap in (20000,30000,50000):
     for pressure in (False,True):
      r,o=m.simulate(c,sig,bars,act,quality,cap,"state",pressure,step=1)
      key=dict(code=code,scope=scope,capital=cap,pressure=pressure)
      for k,v in key.items():r[k]=v;o[k]=v
      rows.append(r);orders.append(o)
      for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
       if len(v):summary.append(dict(**key,period=pe,**m.stats(v)))
      for j,x in ev.iterrows():
       nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";g=r[(r.date>x.date)&(r.date<=nd)]
       if len(g):returns.append(dict(**key,date=x.date,state=x.state,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 P=pd.concat(rows);O=pd.concat(orders);E=pd.DataFrame(returns)
 assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False);pd.DataFrame(summary).to_csv(a.out/"summary.csv",index=False);d.to_csv(a.out/"defensive_adjusted.csv")
 T=[]
 for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","state"]):
  for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   if not len(v):continue
   z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=z[ix].mean(1)
   T.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 T=pd.DataFrame(T);T.to_csv(a.out/"event_summary.csv",index=False);print(T[(T.capital==50000)&T.pressure].round(4).to_string(index=False));print("accounts",len(rows),"rows",len(P),"orders",len(O),"events",len(E),"not flat",int((~E.flat).sum()))
if __name__=="__main__":main()

