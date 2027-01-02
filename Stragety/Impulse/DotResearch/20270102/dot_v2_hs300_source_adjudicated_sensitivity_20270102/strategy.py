"""Source-adjudicated single-date sensitivity only."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
from types import SimpleNamespace
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p,n):s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 h=json.loads((o/"freeze.json").read_text());assert not h["exact_original"] and h["original_seats_unchanged"] and sha(o/"signal_refreeze.csv")==h["signal_sha"]
 M=pd.read_csv(o/"manifest.csv");assert sha(o/"manifest.csv")==h["manifest_sha"];F=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");ev0=F[(F.date=="2025-03-18")&(F.group=="hs300")].iloc[0];ev=SimpleNamespace(**ev0.to_dict(),fresh=True)
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));act0={(x["code"],x["ex"]):x for x in pr}
 m=mod(r/"dot_v2_pulse_affordable_rank_selection_20270102"/"execution.py","stock");K=mod(r/"dot_v2_intraday_dispersion_asset_choice_20270102"/"strategy.py","etf");L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,quality,audit=L.load(r);D=cl.index.tolist()
 R=[];O=[];E=[];B=[];P=[];issues=[]
 for e in M[M.clean].itertuples():
  f=o/e.file;assert sha(f)==e.sha;fx=m.fixture_from_file(f,e.sha)
  for cap in (30000,50000):
   for sc in ("normal","joint"):
    x,b,d,i,c=m.run(fx,ev,cap,sc,"base",act0,D);assert c[0]["max_error"]<1e-6 and c[0]["min_cash"]>=-1e-6
    ids=[fx[1].index(j) for j in ev.picks.split()];exp=sum(np.asarray([int(y) for y in v["qty"].split()])@fx[5][fx[0].index(v["day"]),ids]/v["nav"] for v in d);fee=sum(v["fee"] for v in b)
    x["gate"]=e.gate;x["exposure_days"]=exp;x["fee_total"]=fee;R.append(x);O+=b;issues+=i
    for cost in ("ETF","stock_matched"):
     z,ob=K.replay(ev,"510300",cap,sc,cost,cl,adj,bars,act,quality);B+=ob;E.append(z)
     if x["settled"] and z["settled"]:P.append(dict(date=ev.date,gate=e.gate,capital=cap,scenario=sc,cost=cost,stock=x["ret"],etf=z["ret"],delta=z["ret"]-x["ret"],exposure_delta=z["exposure_days"]-exp,fee_saving=fee-z["fees"],dd_delta=z["dd"]-x["marked_dd"],exact_original=False,cohort="source_adjudicated_synchronized"))
 for n,v in [("stock_paths",R),("stock_orders",O),("etf_paths",E),("etf_orders",B),("paired",P),("issues",issues)]:pd.DataFrame(v).to_csv(o/(n+".csv"),index=False)
 proof=dict(stock_paths=len(R),settled=sum(x["settled"] for x in R),etf_paths=len(E),etf_settled=sum(x["settled"] for x in E),issues=len(issues),pairs=len(P),exact_original=False);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(pd.DataFrame(P).round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


