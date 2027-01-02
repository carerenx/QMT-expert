"""Continuous original pulse state-mode asset substitution with common causal lock."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 s=mod(o/"stock_execution.py","stock");k=mod(o/"etf_execution.py","etf");L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 T=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");T=T[T.group==T.state_pool].sort_values("date");assert T.date.nunique()==len(T);source=r/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv");T=T.merge(M,on=["date","group"],validate="one_to_one").sort_values("date")
 G=pd.read_csv(r/"dot_v2_recovered_official_status_20270102"/"group_coverage.csv");J=pd.read_csv(r/"dot_v2_recovered_official_status_20270102"/"recovered_manifest.csv");reco=r/"dot_v2_recovered_official_status_20270102"
 locks=[];lk=-1
 for e in T.itertuples():
  j=di[e.date];admit=j>lk
  if admit:lk=j+e.hold+5
  locks.append(dict(date=e.date,group=e.group,mode=e.mode,hold=e.hold,admitted=admit,lock_through=D[lk]))
 F=pd.DataFrame(locks).merge(G,on=["date","group"],validate="one_to_many");F["eligible"]=F.admitted&F.fresh&F.combined_clean;F.to_csv(o/"frozen_schedule.csv",index=False)
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));action={(x["code"],x["ex"]):x for x in pr}
 # Preload verified matrices for common event sets, not based on outcomes.
 fixtures={}
 for e in T.itertuples():
  for gate in ("regular","strict"):
   z=F[(F.date==e.date)&(F.gate==gate)].iloc[0]
   if not z.eligible:continue
   if z.old_clean:f=source/"matrices"/e.file;h=e.sha
   else:
    v=J[(J.date==e.date)&(J.group==e.group)&(J.gate==gate)];assert len(v)==1;f=reco/v.file.iloc[0];h=v.sha256.iloc[0]
   fixtures[(e.date,gate)]=s.fixture_from_file(f,h)
 rows=[];orders=[];summary=[];issues=[];refs=[]
 for gate in ("regular","strict"):
  for cap in (30000,50000):
   for sc in ("normal","joint"):
    for cost in ("ETF","stock_matched"):
     for policy in ("stock","hybrid","ETF","cash"):
      cash=float(cap);peak=cash;dd=0.;active=0;closed=True;res=[]
      for e in T.itertuples():
       if (e.date,gate) not in fixtures:continue
       begin=cash;asset=("ETF" if policy=="ETF" or (policy=="hybrid" and e.mode=="jump") else "stock" if policy in ("stock","hybrid") else "cash")
       if not closed:rows.append(dict(date=e.date,gate=gate,capital=cap,scenario=sc,cost=cost,policy=policy,mode=e.mode,asset="blocked_unsettled_prior",start_cash=begin,end_cash=np.nan,ret=np.nan,settled=False));continue
       if asset=="stock":
        fx=fixtures[(e.date,gate)];v,b,d,i,c=s.run(fx,e,cash,sc,"base",action,D);curve=np.asarray(v.pop("nav_curve"));closed=bool(v["settled"]);issues.extend(i);fee=sum(z["fee"] for z in b)
        assert c[0]["max_error"]<1e-6
       elif asset=="ETF":
        code="510300" if e.group=="hs300" else "510500";v,b,curve=k.replay(e,code,cash,sc,cost,cl,adj,bars,act,q);curve=np.asarray(curve);closed=bool(v["settled"]);fee=sum(z["fee"] for z in b)
        assert v["max_error"]<1e-6
       else:curve=np.asarray([cash]);v=dict(ret=0.,settled=True);b=[];fee=0.
       if closed:cash=begin*(1+v["ret"]);assert abs(curve[-1]-cash)<1e-5
       else:cash=float(curve[-1])
       h=np.maximum.accumulate(np.r_[peak,curve]);dd=min(dd,float((np.r_[peak,curve]/h-1).min()));peak=max(peak,float(curve.max()))
       rec=dict(date=e.date,gate=gate,capital=cap,scenario=sc,cost=cost,policy=policy,mode=e.mode,asset=asset,start_cash=begin,end_cash=cash,ret=v["ret"] if closed else np.nan,marked_ret=cash/begin-1,settled=closed,dd_so_far=dd,orders=len(b),fees=fee);rows.append(rec);res.append(rec)
       for x in b:x["capital_initial"]=cap;x["gate"]=gate;x["account_policy"]=policy;x["etf_cost_model"]=cost;orders.append(x)
       if asset!="cash":active+=1
      W=pd.DataFrame(res);summary.append(dict(gate=gate,capital=cap,scenario=sc,cost=cost,policy=policy,events=len(W),active=active,fully_settled=closed,end_nav=cash,net=cash/cap-1,dd=dd,fees=W.fees.sum(),orders=W.orders.sum(),trim3=np.sort(W.marked_ret.to_numpy())[:-3].mean() if len(W)>3 else np.nan,recent_net=np.prod(1+W[W.date>="2024-01-01"].marked_ret)-1))
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);S=pd.DataFrame(summary);R.to_csv(o/"event_paths.csv",index=False);O.to_csv(o/"orders.csv",index=False);S.to_csv(o/"summary.csv",index=False);pd.DataFrame(issues).to_csv(o/"issues.csv",index=False)
 # Same baseline stock policies must be exactly identical for cost variants.
 A=S[S.policy=="stock"].pivot(index=["gate","capital","scenario"],columns="cost",values="net");assert np.allclose(A.ETF,A.stock_matched,atol=1e-10)
 proof=dict(original_dates=len(T),lock_admitted=int(pd.DataFrame(locks).admitted.sum()),eligible=F[F.eligible].groupby("gate").size().to_dict(),accounts=len(S),fully_settled=int(S.fully_settled.sum()),fills=len(O),issues=len(issues),freeze_sha=sha(o/"frozen_schedule.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

