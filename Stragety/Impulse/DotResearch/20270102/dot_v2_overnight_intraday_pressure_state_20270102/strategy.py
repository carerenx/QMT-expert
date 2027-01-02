"""Overnight/intraday pressure state. Historical ETF-only simulator."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd

def module(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def states(gap,day,groups,D):
 rows=[]
 for omit in [-1,0,1,2,3,4]:
    take=groups!=omit
    g=np.nanmedian(gap[:,take],axis=1);d=np.nanmedian(day[:,take],axis=1)
    n=np.isfinite(gap[:,take]).sum(1)
    f=pd.DataFrame(dict(date=D,omit=omit,n=n,gap=g,intraday=d))
    f["gap5"]=f.gap.rolling(5,min_periods=5).sum();f["day5"]=f.intraday.rolling(5,min_periods=5).sum()
    x=f.gap5;y=f.day5
    f["state"]=np.select([x.lt(0)&y.gt(0),x.gt(0)&y.lt(0),x.gt(0)&y.gt(0),x.lt(0)&y.lt(0)],["accumulation","distribution","aligned_up","aligned_down"],default="neutral")
    rows.append(f)
 return pd.concat(rows,ignore_index=True)

def plan(adj,S,policy,offset):
 s=S.reindex(adj.index);start=4+offset;target=[""]*len(adj);label=["cash"]*len(adj);events=[]
 for i in range(start,len(adj),10):
    st=s.iloc[i]
    if st not in ("accumulation","distribution","aligned_up","aligned_down"):st="neutral"
    risk=st in ("accumulation","aligned_up")
    if policy=="mapped":code="510500" if st=="accumulation" else "510300" if st=="aligned_up" else ""
    elif policy=="active300":code="510300" if risk else ""
    elif policy=="active500":code="510500" if risk else ""
    elif policy=="all300":code="510300" if st!="neutral" else ""
    elif policy=="all500":code="510500" if st!="neutral" else ""
    else:raise ValueError(policy)
    events.append(dict(date=adj.index[i],state=st,policy=policy,offset=offset,target=code,entered=bool(code)))
    for j in range(i,min(i+5,len(adj))):target[j]=code;label[j]=st
 return pd.DataFrame(dict(state=label,state_target=target,trend_target="",base_target="",valid=np.arange(len(adj))>=4),index=adj.index),pd.DataFrame(events)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 src=r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz";A=np.load(src);D=A["dates"].tolist();C=A["codes"].tolist();cl=A["close"];op=A["open"];ref=A["preclose"];valid=(A["trade"]==1)&(A["st"]==0)&np.isfinite(cl)&np.isfinite(op)&np.isfinite(ref)&(op>0)&(ref>0)&(cl>0)
 gap=np.full(cl.shape,np.nan,dtype=np.float32);day=gap.copy();np.divide(op,ref,out=gap,where=valid);np.divide(cl,op,out=day,where=valid);np.log(gap,out=gap);np.log(day,out=day)
 groups=np.array([int(hashlib.sha256(c.encode()).hexdigest()[:8],16)%5 for c in C]);Q=states(gap,day,groups,D);Q.to_csv(o/"daily_state.csv",index=False)
 n=400;pd.testing.assert_frame_equal(Q[Q.date<=D[n-1]].reset_index(drop=True),states(gap[:n],day[:n],groups,D[:n]),check_exact=True)
 m=module(a.loader);c,adj,bars,act,quality,audit=m.load(r);S=Q[Q.omit==-1].set_index("date").state;cut=900;v=plan(adj,S,"mapped",0)[0];pd.testing.assert_frame_equal(v.iloc[:cut],plan(adj.iloc[:cut],S.iloc[:cut],"mapped",0)[0]);mut=S.copy();mut.loc[mut.index>=adj.index[cut]]="aligned_up";pd.testing.assert_frame_equal(v.iloc[:cut],plan(adj,mut,"mapped",0)[0].iloc[:cut])
 rows=[];orders=[];events=[];summary=[];returns=[]
 for offset in (0,5):
  for policy in ("mapped","active300","active500","all300","all500"):
    sig,ev=plan(adj,S,policy,offset);events.append(ev)
    for cap in (20000,30000,50000):
     for pressure in (False,True):
      z,b=m.simulate(c,sig,bars,act,quality,cap,"state",pressure,step=1);key=dict(offset=offset,policy=policy,capital=cap,pressure=pressure)
      for k,x in key.items():z[k]=x;b[k]=x
      rows.append(z);orders.append(b)
      for pe,w in [("all",z),("pre2024",z[z.date<"2024-01-01"]),("2024+",z[z.date>="2024-01-01"]),("late2026",z[z.date>="2026-08-07"])]:
       if len(w):summary.append(dict(**key,period=pe,**m.stats(w),exposure=(w.qty>0).mean()))
      for j,x in ev.iterrows():
       nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";g=z[(z.date>x.date)&(z.date<=nd)]
       if len(g):returns.append(dict(**key,date=x.date,state=x.state,entered=x.entered,target=x.target,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 A=pd.concat(rows);B=pd.concat(orders);E=pd.DataFrame(returns);V=pd.concat(events);F=pd.DataFrame(summary);assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for n,x in [("daily",A),("orders",B),("events",V),("results",E),("summary",F)]:x.to_csv(o/(n+".csv"),index=False)
 dm={d:i for i,d in enumerate(adj.index)};T=[]
 for k,g in E[E.policy.isin(["all300","all500"])&E.flat&E.entered].groupby(["offset","policy","capital","pressure","state"]):
  for pe,w in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   if not len(w):continue
   x=w.ret.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=w.date.map(dm)//60,r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));z=bl[ix].sum(1);z=z[:,0]/z[:,1]
   T.append(dict(offset=k[0],policy=k[1],capital=k[2],pressure=k[3],state=k[4],period=pe,n=n,mean=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 T=pd.DataFrame(T);T.to_csv(o/"state_returns.csv",index=False)
 W=E[E.flat&E.entered&E.policy.isin(["mapped","active300","active500"])].pivot(index=["offset","date","state","capital","pressure"],columns="policy",values="ret").dropna().reset_index();W.to_csv(o/"paired.csv",index=False)
 K=[]
 for (off,cap,pressure),g in W.groupby(["offset","capital","pressure"]):
  for ctrl in ["active300","active500"]:
   for pe,w in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
    if not len(w):continue
    d=w.mapped-w[ctrl];bl=pd.DataFrame(dict(block=w.date.map(dm)//60,r=d)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));z=bl[ix].sum(1);z=z[:,0]/z[:,1]
    K.append(dict(offset=off,capital=cap,pressure=pressure,control=ctrl,period=pe,n=len(d),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 K=pd.DataFrame(K);K.to_csv(o/"paired_summary.csv",index=False)
 cv=[]
 for omit in range(5):
  ss=Q[Q.omit==omit].set_index("date").state
  for off in (0,5):
   d=V[(V.offset==off)&(V.policy=="mapped")];_,ee=plan(adj,ss,"mapped",off);assert d.date.tolist()==ee.date.tolist()
   cv.append(dict(omit=omit,offset=off,decisions=len(d),state_same=int((d.state.to_numpy()==ee.state.to_numpy()).sum()),target_same=int((d.target.to_numpy()==ee.target.to_numpy()).sum())))
 pd.DataFrame(cv).to_csv(o/"cohort_stability.csv",index=False)
 (o/"proof.json").write_text(json.dumps(dict(source_sha=hashlib.sha256(src.read_bytes()).hexdigest(),accounts=len(rows),days=len(A),fills=len(B),intervals=len(E),unfinished=int((~E.flat).sum()),prefix=True,future_mutation=True),indent=2))
 print(T[(T.capital==50000)&T.pressure&(T.period=="all")].round(4).to_string(index=False));print(K[(K.capital==50000)&K.pressure].round(4).to_string(index=False));print((o/"proof.json").read_text())
if __name__=="__main__":main()
