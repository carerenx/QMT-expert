"""Matched actual stock-minute replay of frozen resilience/high-vol arms.
Uses independent Study368 kernel and predeclared refill sensitivity.
No broker. Separate strict vs regular and pre-frozen freshness gates.
"""
from pathlib import Path
from types import SimpleNamespace
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("exec_kernel",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 root=a.root;out=a.out;m=module(Path(__file__).parent/"execution.py")
 T=pd.read_csv(out/"actual_targets.csv");M=pd.read_csv(out/"matrix_manifest.csv");assert len(T)==len(M);P=T.merge(M,on=["date","group","policy","known_old"],validate="one_to_one")
 f=json.loads((out/"actual_targets_hash.json").read_text());assert hashlib.sha256((out/"actual_targets.csv").read_bytes()).hexdigest()==f["sha256"]
 F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");F=F[F.excluded_group==-1].set_index("date");D=F.index.tolist();di={d:j for j,d in enumerate(D)}
 g=pd.read_csv(root/"dot_actual_constituent_freshness_gate_20270102"/"freshness_daily.csv");g=g[g.lag==1].set_index("date")
 proof=json.loads((root/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 extra=json.loads((out/"additional_issuer_proof.json").read_text(encoding="utf-8-sig"))
 action={(x["code"],x["ex"]):x for x in proof+extra};assert len(action)==len(proof)+len(extra)
 R=[];O=[];day=[];issues=[];checks=[];skips=[]
 for ev in P.itertuples():
    fresh=bool(g.loc[ev.date,"fresh_stock_pools"]);j=di[ev.date]
    event=SimpleNamespace(date=ev.date,group=ev.group,cohort="existing_calendar" if ev.known_old else "novel_calendar",fresh=fresh,mode="dip",picks=" ".join(c[3:] for c in ev.picks.split()),prior_b5=float(F.b5.iloc[j-1]))
    for gate in ("regular","strict"):
      if not (ev.clean if gate=="regular" else ev.strict_clean):
        skips.append(dict(date=ev.date,group=ev.group,arm=ev.policy,gate=gate,fresh=fresh,cohort=event.cohort,reason="active_day_quality"));continue
      with np.load(out/"matrices"/ev.file) as x:
        assert hashlib.sha256((out/"matrices"/ev.file).read_bytes()).hexdigest()==ev.sha
        fixture=(x["dates"].tolist(),x["codes"].tolist(),x["bars"],x["observed"],x["quality"] if gate=="regular" else x["strict"],x["price"],x["reference"],x["active"],x["st"])
      # Poison every unused ETF bar; replay must be exactly invariant on the
      # previously covered paths. Only event-day completed 10am quote remains.
      fixture[2][1:,:,0,:]=np.nan
      fixture[2][0,:5,0,:]=np.nan
      fixture[2][0,6:,0,:]=np.nan
      for cap in (20000,30000,50000):
       for sc in ("normal","joint"):
        for refill in (True,False):
          r,o,d,i,c=m.run(fixture,event,cap,sc,"base",action,D,refill=refill)
          for v in [r]+o+d+i+c:v["arm"]=ev.policy;v["gate"]=gate;v["refill"]=refill
          R.append(r);O.extend(o);day.extend(d);issues.extend(i);checks.extend(c)
 R=pd.DataFrame(R);O=pd.DataFrame(O);C=pd.DataFrame(checks)
 for n,v in [("results",R),("orders",O),("daily",pd.DataFrame(day)),("issues",pd.DataFrame(issues)),("checks",C),("skipped",pd.DataFrame(skips))]:v.to_csv(out/(n+".csv"),index=False)
 assert (C.max_error<1e-6).all() and (C.min_cash>=-1e-6).all()
 # compare matched same-date settled results, retain all non-settled and
 # coverage exclusions in ledger rather than setting them to zero.
 K=["date","group","capital","scenario","gate","refill","fresh","cohort"]
 V=R[R.settled].pivot(index=K,columns="arm",values=["ret","marked_dd","firstseats"]).dropna().reset_index()
 V.columns=["_".join(x).rstrip("_") for x in V.columns];V["delta"]=V.ret_resilience-V.ret_high_vol;V["dd_delta"]=V.marked_dd_resilience-V.marked_dd_high_vol
 V.to_csv(out/"paired.csv",index=False);S=[]
 for k,v in V.groupby(["gate","capital","scenario","refill"]):
    for pe,w in [("all",v),("fresh",v[v.fresh]),("novel_calendar",v[v.cohort=="novel_calendar"]),("2024+",v[v.date>="2024-01-01"])]:
        if not len(w):continue
        x=w.delta.to_numpy();n=len(x);b=pd.DataFrame(dict(block=w.date.map(di)//60,delta=x)).groupby("block").delta.agg(["sum","count"]).to_numpy()
        rng=np.random.default_rng(20270102);ix=rng.integers(0,len(b),(10000,len(b)));y=b[ix].sum(1);y=y[:,0]/y[:,1]
        S.append(dict(gate=k[0],capital=k[1],scenario=k[2],refill=k[3],period=pe,dates=n,blocks=len(b),resilience=w.ret_resilience.mean(),high_vol=w.ret_high_vol.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(y,.025),hi=np.quantile(y,.975),dd_delta=w.dd_delta.mean(),seats_delta=(w.firstseats_resilience-w.firstseats_high_vol).mean()))
 S=pd.DataFrame(S);S.to_csv(out/"summary.csv",index=False)
 print(R.groupby(["gate","arm","refill"]).settled.agg(["sum","count"]).to_string());print(S[(S.capital==50000)&(S.scenario=="joint")&(S.period.isin(["all","fresh","2024+"]))].round(5).to_string(index=False));print("paths",len(R),"settled",int(R.settled.sum()),"fills",len(O),"issues",len(issues),"max_error",C.max_error.max())
if __name__=="__main__":main()

