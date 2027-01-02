"""Independent frozen novel isolated-mid jump affordability replay."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 h=json.loads((o/"target_freeze.json").read_text());t=o/"actual_targets.csv";assert sha(t)==h["sha"] and sha(o/"rank_freeze.csv")==h["rank_sha"] and sha(o/"quote_audit.csv")==h["quote_sha"]
 T=pd.read_csv(t);M=pd.read_csv(o/"matrix_manifest.csv");N=T.merge(M,on=["date","arm"],validate="one_to_one");assert len(N)==18 and N.clean.all()
 src=r/"dot_v2_pulse_affordable_rank_selection_20270102"
 k=importlib.util.spec_from_file_location("execution",o/"execution.py");m=importlib.util.module_from_spec(k);k.loader.exec_module(m)
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((src/"additional_issuer_proof.json").read_text())+json.loads((o/"issuer_proof.json").read_text(encoding="utf-8-sig"));actions={(x["code"],x["ex"]):x for x in pr}
 D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 results=[];orders=[];daily=[];issues=[];checks=[];pairs=[];skipped=[];exact=0
 for date,w in N.groupby("date"):
  assert len(w)==2
  for gate in ("regular","strict"):
   if gate=="strict" and not w.strict_clean.all():skipped.append(dict(date=date,gate=gate,reason="strict_pair_coverage"));continue
   for sc in ("normal","joint"):
    q={}
    for e in w.itertuples():
     f=o/"matrices"/e.file;assert sha(f)==e.sha
     with np.load(f) as z:
      fx=(z["dates"].tolist(),z["codes"].tolist(),z["bars"],z["observed"],z["strict" if gate=="strict" else "quality"],z["price"],z["reference"],z["active"],z["st"])
     ev=SimpleNamespace(date=date,group=e.group,cohort="novel",fresh=True,mode="jump",picks=" ".join(v[3:] for v in e.picks.split()))
     x,b,d,i,c=m.run(fx,ev,30000,sc,"base",actions,D)
     for j in [x]+b+d+i+c:j["gate"]=gate;j["arm"]=e.arm
     ids=[fx[1].index(j) for j in ev.picks.split()];x["exposure"]=float(np.mean([np.asarray([int(y) for y in v["qty"].split()])@fx[5][fx[0].index(v["day"]),ids]/v["nav"] for v in d]));x["fees"]=sum(v["fee"] for v in b)
     results.append(x);orders+=b;daily+=d;issues+=i;checks+=c;q[e.arm]=x
    a0=q["baseline"];a1=q["affordable"];changed=a0["picks"]!=a1["picks"]
    if not changed:
     for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(float(a0[n])-float(a1[n]))<1e-8
     exact+=1
    if a0["settled"] and a1["settled"]:pairs.append(dict(date=date,gate=gate,scenario=sc,changed=changed,base=a0["ret"],new=a1["ret"],delta=a1["ret"]-a0["ret"],dd_delta=a1["marked_dd"]-a0["marked_dd"],seats_delta=a1["firstseats"]-a0["firstseats"],exposure_delta=a1["exposure"]-a0["exposure"],fee_delta=a1["fees"]-a0["fees"]))
    else:skipped.append(dict(date=date,gate=gate,scenario=sc,reason="unsettled_pair"))
 P=pd.DataFrame(pairs);R=pd.DataFrame(results);O=pd.DataFrame(orders);C=pd.DataFrame(checks);assert (C.max_error<1e-6).all() and (C.min_cash>=-1e-6).all()
 for n,x in [("results",R),("orders",O),("daily",pd.DataFrame(daily)),("checks",C),("issues",pd.DataFrame(issues)),("paired",P),("skips",pd.DataFrame(skipped))]:x.to_csv(o/(n+".csv"),index=False)
 S=[]
 for subset,v in [("all",P),("changed",P[P.changed])]:
  for k,w in v.groupby(["gate","scenario"]):
   x=w.delta.to_numpy();rng=np.random.default_rng(20270102);blocks=pd.DataFrame(dict(block=[di[j]//60 for j in w.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();z=blocks[rng.integers(0,len(blocks),(10000,len(blocks)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(subset=subset,gate=k[0],scenario=k[1],dates=len(w),base=w.base.mean(),new=w.new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if len(x)>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),seats_delta=w.seats_delta.mean(),exposure_delta=w.exposure_delta.mean(),fee_delta=w.fee_delta.mean()))
 S=pd.DataFrame(S);S.to_csv(o/"paired_summary.csv",index=False)
 proof=dict(paths=len(R),settled=int(R.settled.sum()),fills=len(O),issues=len(issues),max_error=float(C.max_error.max()),unchanged_exact=exact,pairs=len(P),target_sha=sha(t),matrix_sha=sha(o/"matrix_manifest.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(P.to_string(index=False));print(S.to_string(index=False));print(proof)
if __name__=="__main__":main()

