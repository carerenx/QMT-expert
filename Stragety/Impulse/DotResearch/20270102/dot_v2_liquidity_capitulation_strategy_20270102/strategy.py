"""Market liquidity/capitulation state following widespread decline.
Only broad ETF actual 5-minute replay; prior-market point-in-time aggregate."""
import argparse,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def plan(b,scope,code):
    amount=b.total_amount/b.active
    rel=amount/amount.rolling(60,min_periods=60).median().shift(1)
    # First oversold breadth-state transition; compare actual contemporaneous
    # per-active-stock turnover and limit-like decline fraction.
    event=b.b5.le(.2)&b.b5.shift(1).gt(.2)&rel.notna()&b.n5.ge(1000)
    label=["cash"]*len(b);target=[""]*len(b);lock=-1;active=None;E=[]
    for i in range(len(b)):
      if i>lock and bool(event.iloc[i]):
        lock=i+10
        st="capitulation" if rel.iloc[i]>=1.5 and b.extreme_down.iloc[i]>=.01 else "quiet" if rel.iloc[i]<=.8 else "ordinary"
        E.append(dict(date=b.index[i],state=st,turn_ratio=rel.iloc[i],extreme_down=b.extreme_down.iloc[i],b5=b.b5.iloc[i],code=code,scope=scope,entered=scope in ("all",st)))
        if scope in ("all",st):active=i
      if active is not None:
        if i>=active+5:active=None
        else:target[i]=code;label[i]=E[-1]["state"]
    return pd.DataFrame(dict(state=label,state_target=target,trend_target="",base_target="",valid=rel.notna()),index=b.index),pd.DataFrame(E)
def test():
    rng=np.random.default_rng(11);n=200;i=pd.date_range("2020-01-01",periods=n).strftime("%Y-%m-%d")
    b=pd.DataFrame(dict(total_amount=rng.uniform(5e11,1e12,n),active=3000,b5=rng.random(n),n5=3000,extreme_down=rng.random(n)*.03),index=i)
    a,_=plan(b,"all","510300")
    pd.testing.assert_frame_equal(a.iloc[:150],plan(b.iloc[:150],"all","510300")[0])
    b.iloc[150:]*=2;pd.testing.assert_frame_equal(a.iloc[:150],plan(b,"all","510300")[0].iloc[:150])
    print("SELF_TEST passed",flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True);test()
 m=mod(a.loader);close,adj,bars,actions,quality,audit=m.load(a.root)
 raw=pd.read_csv(a.root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv")
 b=raw[raw.excluded_group==-1].set_index("date").reindex(adj.index);assert b.b1.notna().all()
 _,e=plan(b,"all","510300");sens=[]
 for k in (-1,0,1,2,3,4):
    z=raw[raw.excluded_group==k].set_index("date").reindex(adj.index);_,g=plan(z,"all","510300")
    f=e.set_index("date").state;q=g.set_index("date").state;u=f.index.union(q.index)
    sens.append(dict(group=k,events=len(g),capitulation=int(g.state.eq("capitulation").sum()),quiet=int(g.state.eq("quiet").sum()),same_dates=len(f.index.intersection(q.index)),same_states=int((f.reindex(u)==q.reindex(u)).sum())))
 pd.DataFrame(sens).to_csv(a.out/"state_sensitivity.csv",index=False)
 R=[];O=[];E=[];events=[];summary=[]
 for code in ("510300","510500"):
  for scope in ("all","capitulation","quiet","ordinary"):
   sig,ev=plan(b,scope,code);events.append(ev)
   for cap in (20000,30000,50000):
    for pressure in (False,True):
     r,o=m.simulate(close,sig,bars,actions,quality,cap,"state",pressure,step=1);key=dict(code=code,scope=scope,capital=cap,pressure=pressure)
     for k,v in key.items():r[k]=v;o[k]=v
     R.append(r);O.append(o)
     for pe,v in [("all",r),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
      if len(v):summary.append(dict(**key,period=pe,**m.stats(v)))
     for j,x in ev.iterrows():
      nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";v=r[(r.date>x.date)&(r.date<=nd)]
      if len(v):E.append(dict(**key,date=x.date,state=x.state,ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
 P=pd.concat(R);O=pd.concat(O);E=pd.DataFrame(E)
 assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False);pd.DataFrame(summary).to_csv(a.out/"summary.csv",index=False)
 T=[]
 for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","state"]):
  for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   if not len(v):continue
   z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=z[ix].mean(1)
   T.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 T=pd.DataFrame(T);T.to_csv(a.out/"event_summary.csv",index=False);print(T[(T.capital==50000)&T.pressure].round(4).to_string(index=False));print(pd.DataFrame(sens));print("accounts",len(R),"rows",len(P),"orders",len(O),"event intervals",len(E),"not flat",int((~E.flat).sum()))
if __name__=="__main__":main()

