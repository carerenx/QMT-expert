"""Independent novel isolated-mid jump: same ETF execution versus frozen stock baseline."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_novel_mid_jump_affordable_20270102";T=pd.read_csv(src/"event_freeze.csv",dtype={"trigger":str});assert T.date.nunique()==9 and T.trigger.eq("510500").all();T.to_csv(o/"frozen_events.csv",index=False)
 # No outcomes used in instrument or timing selection. Equal 30k capital, same hold/entry limits, both cost models.
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,quality,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 m=mod(r/"dot_v2_intraday_dispersion_asset_choice_20270102"/"strategy.py","exec");E=[];O=[]
 for e in T.itertuples():
  for sc in ("normal","joint"):
   for cost in ("ETF","stock_matched"):
    x,b=m.replay(e,"510500",30000,sc,cost,cl,adj,bars,act,quality);assert not x["confirm"];E.append(x);O.extend(b)
 A=pd.DataFrame(E);A.to_csv(o/"etf_paths.csv",index=False);pd.DataFrame(O).to_csv(o/"etf_orders.csv",index=False)
 R=pd.read_csv(src/"results.csv");R=R[R.settled&(R.arm=="baseline")].copy();P=R.merge(A,on=["date","group","mode","capital","scenario"],suffixes=("_stock","_etf"),validate="many_to_many");assert P.settled_etf.all() and len(P)==68
 P["delta"]=P.ret_etf-P.ret_stock
 P["scaled_delta"]=P.ret_etf*np.minimum(1.,P.exposure/P.exposure_days*P.days)-P.ret_stock*np.minimum(1.,P.exposure_days/np.maximum(P.exposure*P.days,1e-12))
 P["exp_delta"]=P.exposure_days-P.exposure*P.days
 P.to_csv(o/"paired.csv",index=False);S=[]
 for k,v in P.groupby(["gate","scenario","cost"]):
  x=v.delta.to_numpy();n=len(x);b=pd.DataFrame(dict(block=[di[d]//60 for d in v.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=b[rng.integers(0,len(b),(10000,len(b)))].sum(1);z=z[:,0]/z[:,1]
  S.append(dict(gate=k[0],scenario=k[1],cost=k[2],dates=n,stock=v.ret_stock.mean(),etf=v.ret_etf.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),scaled_delta=v.scaled_delta.mean(),exposure_delta=v.exp_delta.mean(),fees_delta=(v.fees_stock-v.fees_etf).mean() if "fees_stock" in v else np.nan,positive=int((x>0).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(etf_paths=len(A),settled=int(A.settled.sum()),fills=len(O),pairs=len(P),dates=T.date.nunique(),ledger_error=float(A.max_error.max()),freeze_sha=hashlib.sha256((o/"frozen_events.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S.round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

