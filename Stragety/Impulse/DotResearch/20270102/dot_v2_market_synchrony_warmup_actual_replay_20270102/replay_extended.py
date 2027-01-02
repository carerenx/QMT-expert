"""Re-run exact Study385 state rule with the extended historical warmup.
New 2020+ classified dates held out from the original warmup model; no
threshold tuning. Prior classified date labels must be identical.
"""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
def mod(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=o/"synchrony_extended.csv";bp=json.loads((o/"build_proof.json").read_text());assert hashlib.sha256(src.read_bytes()).hexdigest()==bp["state_sha"]
 m=mod(r/"dot_v2_market_synchrony_state_20270102"/"strategy.py","state");base=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","exec")
 C,adj,bars,act,quality,audit=base.load(r);Q=pd.read_csv(src);S=Q[Q.omit==-1].set_index("date").state
 old=pd.read_csv(r/"dot_v2_market_synchrony_state_20270102"/"events.csv");old=old[(old.code.astype(str)=="510300")&(old.scope=="all")].set_index("date").state
 _,new=m.plan(adj,S,"all","510300");n=new.set_index("date").state;assert n.index.equals(old.index);known=old!="unknown";assert (old[known]==n[known]).all();recovered=set(old.index[(~known)&(n!="unknown")])
 D=adj.index.tolist();di={d:i for i,d in enumerate(D)};events=[];orders=[];daily=[];E=[];summary=[]
 for code in ("510300","510500"):
  for scope in ("all","high","low"):
    sig,ev=m.plan(adj,S,scope,code);ev["new_warmup"]=ev.date.isin(recovered);events.append(ev)
    for cap in (20000,30000,50000):
     for press in (False,True):
      v,b=base.simulate(C,sig,bars,act,quality,cap,"state",press,step=1);key=dict(code=code,scope=scope,capital=cap,pressure=press)
      for k,x in key.items():v[k]=x;b[k]=x
      daily.append(v);orders.append(b)
      for pe,w in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"])]:
       if len(w):summary.append(dict(**key,period=pe,**base.stats(w)))
      for j,x in ev.iterrows():
       nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";g=v[(v.date>x.date)&(v.date<=nd)]
       if len(g):E.append(dict(**key,date=x.date,state=x.state,entered=x.entered,new_warmup=x.new_warmup,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 A=pd.concat(daily);O=pd.concat(orders);E=pd.DataFrame(E);V=pd.concat(events);T=pd.DataFrame(summary)
 assert (A.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for name,x in [("extended_daily",A),("extended_orders",O),("extended_events",V),("extended_results",E),("extended_summary",T)]:x.to_csv(o/(name+".csv"),index=False)
 rows=[]
 for k,g in E[(E.scope=="all")&E.flat&E.entered].groupby(["code","capital","pressure","state"]):
  for pe,w in [("all",g),("new_warmup",g[g.new_warmup]),("2024+",g[g.date>="2024-01-01"])]:
   if not len(w):continue
   x=w.ret.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=w.date.map(di)//60,r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);i=rng.integers(0,len(bl),(10000,len(bl)));b=bl[i].sum(1);b=b[:,0]/b[:,1]
   rows.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,mean=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 X=pd.DataFrame(rows);X.to_csv(o/"extended_event_summary.csv",index=False)
 proof=dict(known_state_invariant=int(known.sum()),recovered_dates=sorted(recovered),calendar_dates=len(old),accounts=len(daily),days=len(A),fills=len(O),unsettled=int((~E.flat).sum()),state_sha=bp["state_sha"]);(o/"extended_replay_proof.json").write_text(json.dumps(proof,indent=2));print(X[(X.capital==50000)&X.pressure].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

