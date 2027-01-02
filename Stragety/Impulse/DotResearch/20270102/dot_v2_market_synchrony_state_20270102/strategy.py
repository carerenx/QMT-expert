"""Causal full-market synchronization regime, executable broad ETF shock strategy."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd

def module(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def synchrony(ret,groups,dates):
 rows=[]
 for j in range(19,len(dates)):
    z=ret[j-19:j+1];valid=np.isfinite(z).all(axis=0)
    for omit in (-1,0,1,2,3,4):
      good=valid&(groups!=omit);n=int(good.sum())
      if n<100:rows.append(dict(date=dates[j],omit=omit,n=n,sync=np.nan));continue
      a=z[:,good];v=np.var(a,axis=0,ddof=1).mean();s=np.var(a.mean(axis=1),ddof=1)/v if v>0 else np.nan
      rows.append(dict(date=dates[j],omit=omit,n=n,sync=float(s)))
 q=pd.DataFrame(rows)
 q["median"]=q.groupby("omit").sync.transform(lambda v:v.shift(1).rolling(252,min_periods=252).median())
 q["state"]=np.where(q["median"].isna(),"unknown",np.where(q.sync>=q["median"],"high","low"))
 return q

def plan(eq,state,scope,code):
 r=eq["510300"].pct_change(5);s=state.reindex(eq.index).shift(5)
 raw=r.le(-.03)&r.shift(1).gt(-.03)
 labels=["cash"]*len(eq);target=[""]*len(eq);lock=-1;active=None;events=[]
 for i in range(len(eq)):
    if i>lock and bool(raw.iloc[i]):
      lock=i+10
      label=s.iloc[i] if s.iloc[i] in ("high","low") else "unknown"
      entered=label!="unknown" and scope in ("all",label)
      events.append(dict(date=eq.index[i],state=label,eq5=r.iloc[i],scope=scope,code=code,entered=entered))
      if entered:active=i
    if active is not None:
      if i>=active+5:active=None
      else:target[i]=code;labels[i]=events[-1]["state"]
 return pd.DataFrame(dict(state=labels,state_target=target,trend_target="",base_target="",valid=np.arange(len(eq))>=20),index=eq.index),pd.DataFrame(events)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 source=r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz";A=np.load(source);D=A["dates"].tolist();C=A["codes"].tolist();cl=A["close"];ref=A["preclose"];valid=(A["trade"]==1)&(A["st"]==0)&np.isfinite(cl)&np.isfinite(ref)&(cl>0)&(ref>0)
 raw=np.full(cl.shape,np.nan,dtype=np.float32);np.divide(cl,ref,out=raw,where=valid);np.log(raw,out=raw)
 groups=np.array([int(hashlib.sha256(c.encode()).hexdigest()[:8],16)%5 for c in C])
 Q=synchrony(raw,groups,D);Q.to_csv(o/"synchrony_daily.csv",index=False)
 # Independently rebuild prefix from inputs then poison all future data.
 n=420;prefix=synchrony(raw[:n],groups,D[:n]);pd.testing.assert_frame_equal(Q[Q.date<=D[n-1]].reset_index(drop=True),prefix,check_exact=True)
 m=module(a.loader);c,adj,bars,act,quality,audit=m.load(r)
 S=Q[Q.omit==-1].set_index("date").state;sig,_=plan(adj,S,"all","510300")
 cut=900;pd.testing.assert_frame_equal(sig.iloc[:cut],plan(adj.iloc[:cut],S.iloc[:cut],"all","510300")[0])
 mutate=S.copy();mutate.iloc[cut:]="high";pd.testing.assert_frame_equal(sig.iloc[:cut],plan(adj,mutate,"all","510300")[0].iloc[:cut])
 rows=[];orders=[];events=[];summary=[];returns=[]
 for code in ("510300","510500"):
  for scope in ("all","high","low"):
    sig,ev=plan(adj,S,scope,code);events.append(ev)
    for cap in (20000,30000,50000):
     for pressure in (False,True):
      z,b=m.simulate(c,sig,bars,act,quality,cap,"state",pressure,step=1)
      key=dict(code=code,scope=scope,capital=cap,pressure=pressure)
      for k,v in key.items():z[k]=v;b[k]=v
      rows.append(z);orders.append(b)
      for pe,v in [("all",z),("pre2024",z[z.date<"2024-01-01"]),("2024+",z[z.date>="2024-01-01"]),("late2026",z[z.date>="2026-08-07"])]:
       if len(v):summary.append(dict(**key,period=pe,**m.stats(v)))
      for j,x in ev.iterrows():
       nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";g=z[(z.date>x.date)&(z.date<=nd)]
       if len(g):returns.append(dict(**key,date=x.date,state=x.state,entered=x.entered,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 P=pd.concat(rows);O=pd.concat(orders);E=pd.DataFrame(returns);V=pd.concat(events)
 assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for name,x in [("daily",P),("orders",O),("event_returns",E),("events",V),("summary",pd.DataFrame(summary))]:x.to_csv(o/(name+".csv"),index=False)
 out=[];dmap={d:i for i,d in enumerate(adj.index)}
 for k,g in E[(E.scope=="all")&E.flat&E.entered].groupby(["code","capital","pressure","state"]):
  for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   if not len(v):continue
   x=v.ret.to_numpy();n=len(x);block=pd.DataFrame(dict(block=v.date.map(dmap)//60,ret=x)).groupby("block").ret.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(block),(10000,len(block)));b=block[ix].sum(1);b=b[:,0]/b[:,1]
   out.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,blocks=len(block),mean=x.mean(),positive=(x>0).mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 T=pd.DataFrame(out);T.to_csv(o/"event_summary.csv",index=False)
 cv=[];base=V[(V.code=="510300")&(V.scope=="all")].set_index("date").state
 for omit in range(5):
  sv=Q[Q.omit==omit].set_index("date").state;_,ev=plan(adj,sv,"all","510300");x=ev.set_index("date").state
  assert list(x.index)==list(base.index)
  cv.append(dict(omit=omit,dates=len(x),known=int((x!="unknown").sum()),equal=int((x==base).sum()),high=int((x=="high").sum()),low=int((x=="low").sum())))
 pd.DataFrame(cv).to_csv(o/"cohort_stability.csv",index=False)
 # same-active stock-independent code control for ETF choice (no cherry picking)
 H=E[(E.scope=="all")&E.flat&E.entered].pivot(index=["date","state","capital","pressure"],columns="code",values="ret").dropna().reset_index();H["small_minus_large"]=H["510500"]-H["510300"];H.to_csv(o/"paired_instruments.csv",index=False)
 (o/"proof.json").write_text(json.dumps(dict(source_sha=hashlib.sha256(source.read_bytes()).hexdigest(),prefix_pass=True,future_mutation_pass=True,accounts=len(rows),daily=len(P),fills=len(O),events=len(E),unsettled=int((~E.flat).sum()),calendar_dates=len(base),state_counts=base.value_counts().to_dict(),state_sha=hashlib.sha256((o/"synchrony_daily.csv").read_bytes()).hexdigest()),indent=2))
 print(T[(T.capital==50000)&T.pressure].round(5).to_string(index=False));print(pd.DataFrame(cv));print((o/"proof.json").read_text())
if __name__=="__main__":main()
