"""Causal planned exposure cap on 30k affordability jumps, actual-minute replay."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def cap_prices(f,ev):
 days,c,b,o,q,p,ref,t,st=f;j=days.index(ev.date);idx=[c.index(k) for k in ev.picks.split()]
 return np.floor(np.minimum(b[j,5,idx,3]*1.01,ref[j,idx]*1.095)*100+1e-8)/100
def planned(px,cap,drag,k):
 out=[]
 for p in px:
  assert np.isfinite(p) and p>0
  n=int(cap/p/100)
  while n and n*100*p+k.fee(n*100*p,1,drag)>cap:n-=1
  out.append(n*100*p+k.fee(n*100*p,1,drag) if n else 0.)
 return np.array(out)
def cap_plan(px,seat,total,drag,k):
 lots=np.zeros(5,dtype=int);cost=np.zeros(5)
 for _ in range(100):
  added=False
  for i,p in enumerate(px):
   q=(lots[i]+1)*100*p;c=q+k.fee(q,1,drag);inc=c-cost[i]
   if c<=seat+1e-8 and cost.sum()+inc<=total+1e-8:lots[i]+=1;cost[i]=c;added=True
  if not added:break
 assert cost.sum()<=total+1e-8 and (cost<=seat+1e-8).all()
 return cost,lots
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 z=r/"dot_v2_pulse_affordable_rank_selection_20270102";prev=mod(z/"strategy.py","prior");k=mod(o/"execution.py","kernel")
 T=pd.read_csv(z/"actual_targets.csv");M=pd.read_csv(z/"matrix_manifest.csv");X=T.merge(M,on=["date","group","capital","mode"],validate="one_to_one").query("capital==30000 and mode=='jump'")
 R0=r/"dot_historical_constituent_true_5m_source_20270102";R1=r/"dot_historical_constituent_true_5m_audit_20270102";R2=r/"dot_v2_recovered_official_status_20270102"
 E=pd.read_csv(R0/"frozen_targets.csv").merge(pd.read_csv(R1/"matrix_manifest.csv"),on=["date","group"],validate="one_to_one");G=pd.read_csv(R2/"group_coverage.csv");J=pd.read_csv(R2/"recovered_manifest.csv")
 d=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=d[d.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((z/"additional_issuer_proof.json").read_text());actions={(x["code"],x["ex"]):x for x in pr}
 baseline=pd.read_csv(z/"results.csv");rows=[];orders=[];checks=[];issues=[];skips=[];exact=0;plans=[]
 for x in X.itertuples():
  e=E[(E.date==x.date)&(E.group==x.group)].iloc[0];ev0=SimpleNamespace(**e.to_dict());ev1=SimpleNamespace(**{**e.to_dict(),"picks":" ".join(y[3:] for y in x.picks.split())})
  for gate in ("regular","strict"):
   if gate=="strict" and not x.strict_clean:continue
   g=G[(G.date==x.date)&(G.group==x.group)&(G.gate==gate)].iloc[0]
   if not g.combined_clean:skips.append(dict(date=x.date,gate=gate,reason="baseline_incomplete"));continue
   if g.old_clean:f=R1/"matrices"/e.file;s=e.sha
   else:
    m=J[(J.date==x.date)&(J.group==x.group)&(J.gate==gate)].iloc[0];f=R2/m.file;s=m.sha256
   f0=prev.fixture(f,s,gate);f1=prev.fixture(z/"matrices"/x.file,x.sha,gate,new=True)
   for sc in ("normal","joint"):
    drag=0 if sc=="normal" else .001;seat=6000.;p0=cap_prices(f0,ev0);p1=cap_prices(f1,ev1);b0=planned(p0,seat,drag,k);b1=planned(p1,seat,drag,k);bb,nn=cap_plan(p1,seat,b0.sum(),drag,k)
    # Unchanged targets leave the original order budget unchanged by construction;
    # the diagnostic is only relevant to changed target groups.
    changed=ev0.picks!=ev1.picks;bb=bb if changed else None
    plans.append(dict(date=x.date,gate=gate,scenario=sc,changed=changed,baseline_commit=float(b0.sum()),full_commit=float(b1.sum()),capped_commit=float(bb.sum()) if bb is not None else float(b0.sum())))
    for arm,fx,ev,budget in [("baseline",f0,ev0,None),("affordable",f1,ev1,None),("capped",f1,ev1,bb)]:
     v,o1,d1,i,c=k.run(fx,ev,30000,sc,"base",actions,D,initial_budget=budget);v["gate"]=gate;v["arm"]=arm;v["changed"]=changed;v["mean_stock_exposure"]=prev.exposure(fx,ev,d1);v["buy_notional"]=sum(a["qty"]*a["price"] for a in o1 if a["side"]==1);v["fee_total"]=sum(a["fee"] for a in o1)
     for q in o1+i+c:q["gate"]=gate;q["arm"]=arm
     if arm!="capped":
      orig=baseline[(baseline.date==x.date)&(baseline.capital==30000)&(baseline.gate==gate)&(baseline.scenario==sc)&(baseline.arm==arm)].iloc[0]
      for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(v[n]-orig[n])<1e-8,(x.date,arm,n)
      exact+=1
     rows.append(v);orders.extend(o1);issues.extend(i);checks.extend(c)
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);C=pd.DataFrame(checks)
 assert (C.max_error<1e-6).all() and (C.min_cash>=-1e-6).all() and not issues
 for n,v in [("results",R),("orders",O),("checks",C),("issues",pd.DataFrame(issues)),("skips",pd.DataFrame(skips)),("planned_exposure",pd.DataFrame(plans))]:v.to_csv(o/(n+".csv"),index=False)
 P=[];K=["date","gate","scenario","changed"]
 for arm in ("affordable","capped"):
  d=R[R.arm==arm].merge(R[R.arm=="baseline"],on=K,suffixes=("_new","_base"),validate="one_to_one")
  for n in ("ret","mean_stock_exposure","firstseats","buy_notional","fee_total","marked_dd"):d[n+"_delta"]=d[n+"_new"]-d[n+"_base"]
  d["comparison"]=arm;P.append(d)
 P=pd.concat(P);P.to_csv(o/"paired.csv",index=False);S=[]
 for subset,v in [("all",P),("changed",P[P.changed])]:
  for keys,d in v.groupby(["comparison","gate","scenario"]):
   for pe,q in [("all",d),("2024+",d[d.date>="2024-01-01"]),("2026",d[d.date>="2026-01-01"])]:
    if not len(q):continue
    x=q.ret_delta.to_numpy();bl=pd.DataFrame(dict(block=[di[i]//60 for i in q.date],r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));a=bl[ix].sum(1);a=a[:,0]/a[:,1]
    S.append(dict(subset=subset,arm=keys[0],gate=keys[1],scenario=keys[2],period=pe,dates=len(x),base=q.ret_base.mean(),new=q.ret_new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if len(x)>3 else np.nan,lo=np.quantile(a,.025),hi=np.quantile(a,.975),seats=q.firstseats_delta.mean(),exposure=q.mean_stock_exposure_delta.mean(),buy_notional=q.buy_notional_delta.mean(),fees=q.fee_total_delta.mean(),dd=q.marked_dd_delta.mean()))
 S=pd.DataFrame(S);S.to_csv(o/"paired_summary.csv",index=False);proof=dict(paths=len(R),settled=int(R.settled.sum()),fills=len(O),exact=exact,issues=len(issues),ledger_error=float(C.max_error.max()));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.scenario=="joint")&(S.period.isin(["all","2024+"]))].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()
