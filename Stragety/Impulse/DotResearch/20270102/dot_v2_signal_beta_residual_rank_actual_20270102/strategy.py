"""Paired actual residual-rank alternative vs unchanged original frozen stock and ETF."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p,n):s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def fixture(f,h,gate):
 assert sha(f)==h
 with np.load(f) as a:return a["dates"].tolist(),a["codes"].tolist(),a["bars"],a["observed"],a["quality" if gate=="regular" else "strict"],a["price"],a["reference"],a["active"],a["st"]
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;h=json.loads((o/"target_freeze.json").read_text());assert sha(o/"actual_targets.csv")==h["sha"] and sha(o/"signal_audit.csv")==h["signal_sha"]
 V=json.loads((o/"holding_freeze.json").read_text());assert sha(o/"matrix_manifest.csv")==V["matrix_sha"] and sha(o/"issuer_proof.json")==V["issuer_sha"];M=pd.read_csv(o/"matrix_manifest.csv");T=pd.read_csv(o/"actual_targets.csv",dtype={"trigger":str}).merge(pd.read_csv(o/"event_freeze.csv",dtype={"trigger":str})[["date","folder","cohort"]],on="date",validate="many_to_one").merge(M,on=["date","arm"],validate="one_to_one",suffixes=("","_matrix"));assert len(T)==74
 D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:j for j,d in enumerate(D)};m=mod(o/"execution.py","stock")
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_pulse_affordable_rank_selection_20270102"/"additional_issuer_proof.json").read_text())
 for name in ("dot_v2_novel_mid_jump_affordable_20270102","dot_v2_novel_large_jump_etf_validation_20270102","dot_v2_recent_cross_jump_coverage_20270102","dot_v2_novel_dip_asset_validation_20270102"):pr+=json.loads((r/name/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 pr+=json.loads((o/"issuer_proof.json").read_text(encoding="utf-8-sig"));action={(x["code"],x["ex"]):x for x in pr}
 R=[];O=[];C=[];P=[];issues=[];skips=[];exact=0;unchanged=0
 def replay(fx,ev,cap,sc):
  x,b,d,i,c=m.run(fx,ev,cap,sc,"base",action,D);assert c[0]["max_error"]<1e-6 and c[0]["min_cash"]>=-1e-6
  ids=[fx[1].index(j) for j in ev.picks.split()];x["exposure_days"]=sum(np.asarray([int(y) for y in z["qty"].split()])@fx[5][fx[0].index(z["day"]),ids]/z["nav"] for z in d);x["fees"]=sum(z["fee"] for z in b)
  return x,b,i,c
 for date,g in T.groupby("date",sort=True):
  e0=g.iloc[0];src=r/e0.folder;ms=pd.read_csv(src/"matrix_manifest.csv");z=ms[(ms.date==date)&(ms.arm=="baseline")].iloc[0];prior_src=r/"dot_v2_novel_jump_capital_transfer_20270102" if e0.folder=="dot_v2_novel_mid_jump_affordable_20270102" else src
  hist=pd.read_csv(prior_src/"stock_paths.csv");etfs=pd.read_csv(prior_src/"etf_paths.csv")
  for gate in ("regular","strict"):
   if not (z.clean if gate=="regular" else z.strict_clean):continue
   fb=fixture(src/"matrices"/z.file,z.sha,gate)
   for cap in (30000,50000):
    for sc in ("normal","joint"):
     base_ev=SimpleNamespace(date=date,group=e0.group,cohort=e0.cohort,fresh=True,mode=e0["mode"],picks=" ".join(x[3:] for x in e0.baseline.split()));base,b,i,c=replay(fb,base_ev,cap,sc)
     hist0=hist[(hist.date==date)&(hist.gate==gate)&(hist.capital==cap)&(hist.scenario==sc)];assert len(hist0)==1
     for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(float(base[n])-float(hist0.iloc[0][n]))<1e-8,(date,gate,cap,sc,n)
     exact+=1;etf=etfs[(etfs.date==date)&(etfs.capital==cap)&(etfs.scenario==sc)&(etfs.cost=="ETF")];assert len(etf)==1
     for e in g.itertuples():
      if not (e.clean if gate=="regular" else e.strict_clean):skips.append(dict(date=date,arm=e.arm,gate=gate,capital=cap,scenario=sc,reason="coverage"));continue
      fx=fixture(o/"matrices"/e.file,e.sha,gate);ev=SimpleNamespace(date=date,group=e.group,cohort=e.cohort,fresh=True,mode=e.mode,picks=" ".join(v[3:] for v in e.picks.split()));x,b,i,c=replay(fx,ev,cap,sc)
      if not bool(e.changed):
       for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(float(x[n])-float(base[n]))<1e-8,(date,gate,cap,sc,n,"unchanged")
       unchanged+=1
      for y in [x]+b+i+c:y["gate"]=gate;y["arm"]=e.arm
      R.append(x);O+=b;issues+=i;C+=c
      if not x["settled"] or not base["settled"]:skips.append(dict(date=date,arm=e.arm,gate=gate,capital=cap,scenario=sc,reason="unsettled"));continue
      P.append(dict(date=date,mode=e.mode,group=e.group,cohort=e.cohort,gate=gate,arm=e.arm,capital=cap,scenario=sc,changed=e.changed,base=base["ret"],new=x["ret"],ETF=etf.ret.iloc[0],delta=x["ret"]-base["ret"],delta_etf=x["ret"]-etf.ret.iloc[0],dd_delta=x["marked_dd"]-base["marked_dd"],exposure_delta=x["exposure_days"]-base["exposure_days"],fee_delta=x["fees"]-base["fees"],seats_delta=x["firstseats"]-base["firstseats"]))
 P=pd.DataFrame(P);R=pd.DataFrame(R);O=pd.DataFrame(O);C=pd.DataFrame(C);S=[]
 for k,w in P.groupby(["gate","capital","scenario","mode","arm"]):
  for sub,g in [("all",w),("changed",w[w.changed])]:
   if not len(g):continue
   x=g.delta.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=[di[v]//60 for v in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(gate=k[0],capital=k[1],scenario=k[2],mode=k[3],arm=k[4],subset=sub,dates=n,base=g.base.mean(),new=g.new.mean(),ETF=g.ETF.mean(),delta=x.mean(),delta_etf=g.delta_etf.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),dd_delta=g.dd_delta.mean(),exposure_delta=g.exposure_delta.mean(),fee_delta=g.fee_delta.mean(),seats_delta=g.seats_delta.mean()))
 S=pd.DataFrame(S)
 for n,v in [("results",R),("orders",O),("checks",C),("issues",pd.DataFrame(issues)),("skips",pd.DataFrame(skips)),("paired",P),("summary",S)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(paths=len(R),settled=int(R.settled.sum()),fills=len(O),pairs=len(P),baseline_exact=exact,unchanged_exact=unchanged,issues=len(issues),max_error=float(C.max_error.max()),target_sha=h["sha"],matrix_sha=sha(o/"matrix_manifest.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()



