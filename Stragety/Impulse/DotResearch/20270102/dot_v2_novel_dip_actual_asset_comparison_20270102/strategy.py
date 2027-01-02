"""Frozen novel acute-dip stocks versus same triggering ETF, real bars."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 h=json.loads((o/"target_freeze.json").read_text());t=o/"actual_targets.csv";assert sha(t)==h["sha"] and sha(o/"rank_freeze.csv")==h["rank_sha"] and sha(o/"quote_audit.csv")==h["quote_sha"]
 V0=json.loads((o/"holding_freeze.json").read_text());assert sha(o/"matrix_manifest.csv")==V0["matrix_manifest_sha"] and sha(o/"issuer_proof.json")==V0["issuer_sha"] and sha(o/"daily_coverage.csv")==V0["coverage_sha"];T=pd.read_csv(t);M=pd.read_csv(o/"matrix_manifest.csv");F=pd.read_csv(o/"event_freeze.csv");N=T.merge(M,on=["date","arm"],validate="one_to_one").merge(F[["date","cohort","trigger"]],on="date",validate="one_to_one");assert len(N)<=19 and len(N)>0
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_pulse_affordable_rank_selection_20270102"/"additional_issuer_proof.json").read_text())+json.loads((r/"dot_v2_novel_mid_jump_affordable_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_novel_large_jump_etf_validation_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((o/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 action={(x["code"],x["ex"]):x for x in pr}
 m=mod(o/"execution.py","stock");K=mod(o/"etf_execution.py","etf");L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,quality,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 R=[];O=[];B=[];issues=[];skips=[];rows=[];ledger=[]
 for e in N.itertuples():
  f=o/"matrices"/e.file;assert sha(f)==e.sha
  ev=SimpleNamespace(date=e.date,group=e.group,cohort=e.cohort,fresh=True,mode="dip",picks=" ".join(v[3:] for v in e.picks.split()),trigger=str(e.trigger))
  for cap in (30000,50000):
   for sc in ("normal","joint"):
    etfs={}
    for cost in ("ETF","stock_matched"):
     z,b=K.replay(ev,str(e.trigger),cap,sc,cost,cl,adj,bars,act,quality);B.extend(b);rows.append(z);etfs[cost]=z
    for gate in ("regular","strict"):
     if not (e.clean if gate=="regular" else e.strict_clean):skips.append(dict(date=e.date,gate=gate,capital=cap,scenario=sc,reason="stock_source_coverage"));continue
     with np.load(f) as a:fx=(a["dates"].tolist(),a["codes"].tolist(),a["bars"],a["observed"],a["quality" if gate=="regular" else "strict"],a["price"],a["reference"],a["active"],a["st"])
     x,b,d,i,c=m.run(fx,ev,cap,sc,"base",action,D);assert c[0]["max_error"]<1e-6 and c[0]["min_cash"]>=-1e-6
     ids=[fx[1].index(j) for j in ev.picks.split()];exp=sum(np.asarray([int(y) for y in v["qty"].split()])@fx[5][fx[0].index(v["day"]),ids]/v["nav"] for v in d);fee=sum(v["fee"] for v in b);x["exposure_days"]=exp;x["fee_total"]=fee
     for y in [x]+b+i+c:y["gate"]=gate
     R.append(x);O.extend(b);issues.extend(i);ledger.extend(c)
     for cost,z in etfs.items():
      if x["confirmed"]!=z["confirm"]:skips.append(dict(date=e.date,gate=gate,capital=cap,scenario=sc,reason="trigger_confirmation_mismatch"));continue
      if not x["settled"] or not z["settled"]:skips.append(dict(date=e.date,gate=gate,capital=cap,scenario=sc,reason="unsettled_pair"));continue
      P=dict(date=e.date,cohort=e.cohort,gate=gate,capital=cap,scenario=sc,cost=cost,stock=x["ret"],etf=z["ret"],delta=z["ret"]-x["ret"],exposure_delta=z["exposure_days"]-exp,scaled_delta=z["ret"]*min(1.,exp/max(z["exposure_days"],1e-12))-x["ret"]*min(1.,z["exposure_days"]/max(exp,1e-12)),fee_saving=fee-z["fees"],dd_delta=z["dd"]-x["marked_dd"])
      P["picks"]=ev.picks;P["state"]="all";P["stock_exposure_days"]=exp;P["etf_exposure_days"]=z["exposure_days"];P["stock_orders"]=len(b);P["etf_orders"]=z["orders"];P["stock_first_seats"]=x["firstseats"];P["etf_first_qty"]=z["first_qty"];x.setdefault("pairs",[]).append(P)
 P=pd.DataFrame([p for x in R for p in x.pop("pairs",[])]);R=pd.DataFrame(R);A=pd.DataFrame(rows);Q=pd.DataFrame(O);E=pd.DataFrame(B);C=pd.DataFrame(ledger)
 for n,v in [("stock_paths",R),("stock_orders",Q),("etf_paths",A),("etf_orders",E),("paired",P),("checks",C),("issues",pd.DataFrame(issues)),("skips",pd.DataFrame(skips))]:v.to_csv(o/(n+".csv"),index=False)
 S=[]
 for k,w in P.groupby(["gate","capital","scenario","cost"]):
  for cohort,g in [("all",w),*list(w.groupby("cohort"))]:
   x=g.delta.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(gate=k[0],capital=k[1],scenario=k[2],cost=k[3],cohort=cohort,dates=n,stock=g.stock.mean(),etf=g.etf.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),scaled_delta=g.scaled_delta.mean(),exposure_delta=g.exposure_delta.mean(),fee_saving=g.fee_saving.mean(),dd_delta=g.dd_delta.mean(),positive=int((x>0).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(stock_paths=len(R),stock_settled=int(R.settled.sum()),stock_fills=len(Q),etf_paths=len(A),etf_settled=int(A.settled.sum()),etf_fills=len(E),matched_pairs=len(P),issues=len(issues),max_error=float(max(C.max_error.max(),A.max_error.max())),target_sha=sha(t),matrix_sha=sha(o/"matrix_manifest.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()



