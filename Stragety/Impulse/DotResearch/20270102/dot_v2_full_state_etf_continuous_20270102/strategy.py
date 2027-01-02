"""Full 79-event direct continuous ETF benchmark, fixed original causal state/lock."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 M=mod(o/"execution.py","exec");T=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});T=T[T.hold>0].sort_values("j");assert T.date.nunique()==79
 h=T.j.to_numpy();assert (h[1:]>h[:-1]+T.hold.to_numpy()[:-1]+5).all();T.to_csv(o/"frozen_events.csv",index=False)
 P=[];O=[];S=[]
 for cap in (30000,50000):
  for sc in ("normal","joint"):
   for cost in ("ETF","stock_matched"):
    for pol in ("trigger","all300","all500","dip_only","jump_only","cash"):
     cash=float(cap);peak=cash;dd=0.;res=[];closed=True;counts=0
     for e in T.itertuples():
      enter=pol in ("trigger","all300","all500") or (pol=="dip_only" and e.mode=="dip") or (pol=="jump_only" and e.mode=="jump")
      code="510300" if pol=="all300" else "510500" if pol=="all500" else e.trigger
      before=cash;assert closed
      if enter:
       ev=SimpleNamespace(date=e.date,group=e.state,mode=e.mode,trigger=e.trigger);v,b,c=M.replay(ev,code,cash,sc,cost,cl,adj,bars,act,q);closed=bool(v["settled"]);assert closed
       cash*=1+v["ret"];c=np.asarray(c);assert abs(c[-1]-cash)<1e-5
       y=np.maximum.accumulate(np.r_[peak,c]);dd=min(dd,float((np.r_[peak,c]/y-1).min()));peak=max(peak,float(c.max()));counts+=1
       for z in b:z["policy"]=pol;z["initial_capital"]=cap;O.append(z)
      else:v=dict(orders=0,fees=0.,exposure_days=0.,confirm=False)
      z=dict(date=e.date,mode=e.mode,state=e.state,code=code,policy=pol,capital=cap,scenario=sc,cost=cost,entered=enter,ret=cash/before-1,start_cash=before,end_cash=cash,dd_so_far=dd,orders=v["orders"],fees=v["fees"],exposure_days=v["exposure_days"],confirmed=v["confirm"]);P.append(z);res.append(z)
     A=pd.DataFrame(res);S.append(dict(policy=pol,capital=cap,scenario=sc,cost=cost,dates=len(A),entered=counts,net=cash/cap-1,dd=dd,fees=A.fees.sum(),orders=A.orders.sum(),exposure_days=A.exposure_days.sum(),trim3=np.prod(1+np.sort(A.ret.to_numpy())[:-3])-1,recent_net=np.prod(1+A[A.date>="2024-01-01"].ret)-1))
 R=pd.DataFrame(P);B=pd.DataFrame(O);S=pd.DataFrame(S);R.to_csv(o/"event_paths.csv",index=False);B.to_csv(o/"orders.csv",index=False);S.to_csv(o/"summary.csv",index=False)
 X=R.pivot(index=["date","mode","state","capital","scenario","cost"],columns="policy",values="ret").reset_index();U=[]
 for key,g in X.groupby(["capital","scenario","cost"]):
  for control in ("all300","all500","dip_only","jump_only"):
   x=(np.log1p(g.trigger)-np.log1p(g[control])).to_numpy();n=len(x);bl=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
   U.append(dict(capital=key[0],scenario=key[1],cost=key[2],control=control,dates=n,delta_log_mean=x.mean(),trim3=np.sort(x)[:-3].mean(),lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 X.to_csv(o/"paired.csv",index=False);Q=pd.DataFrame(U);Q.to_csv(o/"paired_summary.csv",index=False)
 proof=dict(events=len(T),accounts=len(S),all_settled=True,fills=len(B),freeze_sha=hashlib.sha256((o/"frozen_events.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(Q[(Q.capital==30000)&(Q.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

