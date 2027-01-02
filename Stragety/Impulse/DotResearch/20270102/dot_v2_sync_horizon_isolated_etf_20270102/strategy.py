"""Study 413: same ex-ante synchrony holding rule transferred to isolated ETF events."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_isolated_index_pulse_state_20270102";m=mod(src/"strategy.py","isolated");loader=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","loader");cl,adj,bars,act,q,audit=loader.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 T=pd.read_csv(src/"frozen_events.csv",dtype={"trigger":str});T=T[T.hold>0].copy();Q=pd.read_csv(r/"dot_v2_market_synchrony_warmup_source_20270102"/"synchrony_extended.csv");S=Q[Q.omit==-1].set_index("date").state;T["prior"]=[D[j-1] for j in T.j];T["sync_state"]=T.prior.map(S);assert T.sync_state.isin(["high","low"]).all();T.to_csv(o/"frozen_states.csv",index=False)
 old=pd.read_csv(src/"paths.csv",dtype={"code":str});rows=[];orders=[];daily=[];exact=0;unc=0
 for e in T.itertuples():
  long=e.hold;short=6 if e.mode=="dip" else 2;h0=(e.sync_state=="high" if e.mode=="dip" else e.sync_state=="low")
  for code in ("510300","510500"):
   for cap in (20000,30000,50000):
    for pressure in (False,True):
     prior=None
     for pol in ("baseline","mapped","inverse","fixed_short"):
      h=short if pol=="fixed_short" or (pol=="mapped" and h0) or (pol=="inverse" and not h0) else long
      ev=SimpleNamespace(**{**e._asdict(),"hold":h})
      v,b,d=m.replay(ev,code,cap,pressure,cl,adj,bars,act,q)
      for x in [v]+b+d:x["policy"]=pol;x["sync_state"]=e.sync_state;x["hold_days"]=h
      v["exposure_days"]=sum(x["qty"]*cl[code].loc[x["day"]]/x["nav"] for x in d)
      v["fee_total"]=sum(x["fee"] for x in b)
      if pol=="baseline":
       f=old[(old.date==e.date)&(old.code==code)&(old.capital==cap)&(old.pressure==pressure)];assert len(f)==1
       for k in ["ret","dd","orders"]:assert abs(v[k]-float(f.iloc[0][k]))<1e-8
       exact+=1;prior=v
      elif h==long:
       for k in ["ret","dd","orders","exposure_days"]:assert abs(v[k]-prior[k])<1e-8
       unc+=1
      assert v["ledger_error"]<1e-6
      rows.append(v);orders.extend(b);daily.extend(d)
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);A=pd.DataFrame(daily);P=[]
 K=["date","code","capital","pressure","state","mode","sync_state"]
 for pol in ("mapped","inverse","fixed_short"):
  a0=R[(R.policy=="baseline")&R.settled];a1=R[(R.policy==pol)&R.settled];g=a1.merge(a0,on=K,suffixes=("_new","_base"),validate="one_to_one");g["policy"]=pol;g["delta"]=g.ret_new-g.ret_base;g["dd_delta"]=g.dd_new-g.dd_base;g["days_delta"]=g.exposure_days_new-g.exposure_days_base;g["matched_delta"]=g.ret_new-g.ret_base*g.exposure_days_new/np.maximum(g.exposure_days_base,1e-12);P.append(g)
 P=pd.concat(P);S=[]
 for k,v in P.groupby(["policy","code","capital","pressure","mode"]):
  for pe,w in [("all",v),("2024+",v[v.date>="2024-01-01"])]:
   if not len(w):continue
   x=w.delta.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=[di[j]//60 for j in w.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(policy=k[0],code=k[1],capital=k[2],pressure=k[3],mode=k[4],period=pe,dates=n,base=w.ret_base.mean(),new=w.ret_new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),dd_delta=w.dd_delta.mean(),days_delta=w.days_delta.mean(),matched_delta=w.matched_delta.mean()))
 S=pd.DataFrame(S)
 for n,v in [("results",R),("orders",O),("daily",A),("paired",P),("summary",S)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(paths=len(R),settled=int(R.settled.sum()),fills=len(O),base_exact=exact,unchanged_exact=unc,ledger_error=float(R.ledger_error.max()),calendar_dates=T.date.nunique(),freeze_sha=hashlib.sha256((o/"frozen_states.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

