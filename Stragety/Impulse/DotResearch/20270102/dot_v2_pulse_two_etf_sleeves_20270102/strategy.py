"""Two broad ETF sleeves in full acute state calendar, actual integer lots and matched costs."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 M=mod(r/"dot_v2_full_state_etf_continuous_20270102"/"execution.py","exec");T=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});T=T[T.hold>0].sort_values("j");assert len(T)==79
 R=[];O=[];S=[]
 for cap in (30000,50000):
  for sc in ("normal","joint"):
   for policy in ("trigger","opposite","split_all","isolated_opposite_sync_split","fixed300","fixed500"):
    cash=float(cap);peak=cash;dd=0.;res=[]
    for e in T.itertuples():
     other="510500" if e.trigger=="510300" else "510300";before=cash
     chosen=[(e.trigger,1.)] if policy=="trigger" else [(other,1.)] if policy=="opposite" else [("510300",.5),("510500",.5)] if policy=="split_all" else [("510300",1.)] if policy=="fixed300" else [("510500",1.)] if policy=="fixed500" else [(other,1.)] if e.state in ("isolated_large","isolated_mid") else [("510300",.5),("510500",.5)]
     ev=SimpleNamespace(date=e.date,group=e.state,mode=e.mode,trigger=e.trigger);curves=[];fee=0.;exp=0.;n=0;newcash=0.
     for code,weight in chosen:
      a0=before*weight;v,b,c=M.replay(ev,code,a0,sc,"ETF",cl,adj,bars,act,q);assert v["settled"];end=a0*(1+v["ret"]);c=np.asarray(c);assert abs(c[-1]-end)<1e-5
      newcash+=end;curves.append(c);fee+=v["fees"];exp+=weight*v["exposure_days"];n+=len(b)
      for x in b:x["policy"]=policy;x["initial_capital"]=cap;x["seat_weight"]=weight;O.append(x)
     m=max(len(x) for x in curves);curve=sum(np.pad(x,(0,m-len(x)),mode="edge") for x in curves);assert abs(curve[0]-before)<1e-6 and abs(curve[-1]-newcash)<1e-6
     cash=newcash;h=np.maximum.accumulate(np.r_[peak,curve]);dd=min(dd,float((np.r_[peak,curve]/h-1).min()));peak=max(peak,float(curve.max()))
     z=dict(date=e.date,mode=e.mode,state=e.state,policy=policy,capital=cap,scenario=sc,ret=cash/before-1,start_cash=before,end_cash=cash,dd_so_far=dd,fees=fee,orders=n,exposure_days=exp,seats=len(chosen));R.append(z);res.append(z)
    A=pd.DataFrame(res);S.append(dict(policy=policy,capital=cap,scenario=sc,events=len(A),net=cash/cap-1,dd=dd,fees=A.fees.sum(),orders=A.orders.sum(),exposure=A.exposure_days.sum(),trim3=np.prod(1+np.sort(A.ret.to_numpy())[:-3])-1,recent_net=np.prod(1+A[A.date>="2024-01-01"].ret)-1))
 X=pd.DataFrame(R);B=pd.DataFrame(O);S=pd.DataFrame(S);X.to_csv(o/"event_paths.csv",index=False);B.to_csv(o/"orders.csv",index=False);S.to_csv(o/"summary.csv",index=False)
 P=X.pivot(index=["date","mode","state","capital","scenario"],columns="policy",values="ret").reset_index();T0=[]
 for key,w in P.groupby(["capital","scenario"]):
  for mode,g in [("all",w),*list(w.groupby("mode"))]:
   for pol in ("opposite","split_all","isolated_opposite_sync_split"):
    d=np.log1p(g[pol])-np.log1p(g.trigger);n=len(d);bl=pd.DataFrame(dict(block=[di[x]//60 for x in g.date],x=d.to_numpy())).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
    T0.append(dict(capital=key[0],scenario=key[1],mode=mode,policy=pol,dates=n,delta_log_mean=d.mean(),trim3=np.sort(d.to_numpy())[:-3].mean(),lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 V=pd.DataFrame(T0);P.to_csv(o/"paired.csv",index=False);V.to_csv(o/"paired_summary.csv",index=False)
 proof=dict(events=79,accounts=len(S),fills=len(B),all_settled=True,portfolio_curve_aligned=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(V[(V.capital==30000)&(V.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

