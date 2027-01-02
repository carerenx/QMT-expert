"""2019 historical-only separate daily-open proxy; no actual-minute claim."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_older_independent_source_20270102";k=mod(src/"daily_proxy.py","daily");m=mod(r/"dot_v2_market_synchrony_state_20270102"/"strategy.py","state")
 data,adj,actions,audit=k.prepare(r,src);audit.to_csv(o/"etf_daily_audit.csv",index=False)
 adj=adj.loc[adj.index<="2019-12-31",["510300","510500"]]
 z=pd.read_csv(o/"synchrony_extended.csv");S=z[z.omit==-1].set_index("date").state
 rows=[];orders=[];returns=[];events=[]
 for code in ("510300","510500"):
  for scope in ("all","high","low"):
   sig,ev=m.plan(adj,S,scope,code);ev=ev.reset_index(drop=True);events.append(ev)
   for cap in (20000,30000,50000):
    for impact in (.0015,.003):
     q,b=k.sim(data,sig,actions,code,cap,impact)
     meta=dict(code=code,scope=scope,capital=cap,impact=impact)
     for n,v in meta.items():q[n]=v;b[n]=v
     rows.append(q);orders.append(b)
     for j,e in ev.iterrows():
      if e.date<"2019-01-01" or e.state=="unknown":continue
      nd=ev.date.iloc[j+1] if j+1<len(ev) else "2019-12-31";g=q[(q.date>e.date)&(q.date<=nd)]
      if len(g):returns.append(dict(**meta,date=e.date,state=e.state,entered=e.entered,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 R=pd.concat(rows);O=pd.concat(orders);E=pd.DataFrame(returns);V=pd.concat(events);assert (R.cash>=-1e-6).all() and (O.signal_date<O.date).all()
 for n,x in [("daily",R),("orders",O),("events",V),("event_returns",E)]:x.to_csv(o/(n+".csv"),index=False)
 W=E[(E.scope=="all")&E.flat&E.entered];H=W.pivot(index=["date","state","capital","impact"],columns="code",values="ret").dropna().reset_index();H["mid_minus_large"]=H["510500"]-H["510300"];H.to_csv(o/"paired.csv",index=False)
 summaries=[]
 for k,g in W.groupby(["code","capital","impact","state"]):
  x=g.ret.to_numpy();summaries.append(dict(code=k[0],capital=k[1],impact=k[2],state=k[3],dates=len(x),mean=x.mean(),trim3=np.sort(x)[:-3].mean() if len(x)>3 else np.nan))
 Q=pd.DataFrame(summaries);Q.to_csv(o/"summary.csv",index=False)
 proof=dict(accounts=len(rows),days=len(R),fills=len(O),known_2019_events=int(H.date.nunique()),not_flat=int((~E.flat).sum()),source_sha=hashlib.sha256((o/"synchrony_extended.csv").read_bytes()).hexdigest(),execution="daily_open_proxy_only");(o/"proof.json").write_text(json.dumps(proof,indent=2));print(H[H.capital==50000].round(5).to_string(index=False));print(Q[Q.capital==50000].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

