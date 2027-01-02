"""All exact-fresh stock/ETF matches on full pulse calendar and independent cohort hybrid."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 S=mod(r/"dot_v2_continuous_state_hybrid_pulse_20270102"/"stock_execution.py","stock");K=mod(r/"dot_v2_full_state_etf_continuous_20270102"/"execution.py","etf");L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 E=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});E=E[E.hold>0].sort_values("j");E["group"]=E.trigger.map({"510300":"hs300","510500":"zz500"});assert E.date.nunique()==79
 src=r/"dot_historical_constituent_true_5m_audit_20270102";reco=r/"dot_v2_recovered_official_status_20270102"
 T=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");T=T.merge(pd.read_csv(src/"matrix_manifest.csv"),on=["date","group"],validate="one_to_one");G=pd.read_csv(reco/"group_coverage.csv");J=pd.read_csv(reco/"recovered_manifest.csv")
 novel_paths=["dot_v2_novel_mid_jump_affordable_20270102","dot_v2_novel_large_jump_etf_validation_20270102","dot_v2_recent_cross_jump_coverage_20270102","dot_v2_novel_dip_asset_validation_20270102"];N=[]
 for name in novel_paths:
  d=r/name;t=pd.read_csv(d/"actual_targets.csv");t=t[t.arm=="baseline"].merge(pd.read_csv(d/"matrix_manifest.csv"),on=["date","arm"],validate="one_to_one");t["folder"]=name;N.append(t)
 N=pd.concat(N,ignore_index=True);assert N.date.nunique()==40
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_pulse_affordable_rank_selection_20270102"/"additional_issuer_proof.json").read_text())
 for name in novel_paths:pr+=json.loads((r/name/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 actions={(x["code"],x["ex"]):x for x in pr};fresh=pd.read_csv(r/"dot_actual_constituent_freshness_gate_20270102"/"freshness_daily.csv");fresh=fresh[fresh.lag==1].set_index("date");fixtures={};events={};F=[]
 for e in E.itertuples():
  for gate in ("regular","strict"):
   reason="stale_members";f=None;h=None;owner=None;event=None
   t=N[(N.date==e.date)&(N.group==e.group)]
   if len(t):
    x=t.iloc[0];reason="novel_coverage";owner="novel"
    if (x.clean if gate=="regular" else x.strict_clean):
     f=r/x.folder/"matrices"/x.file;h=x.sha;event=SimpleNamespace(date=e.date,group=e.group,mode=e.mode,cohort=e.state,fresh=True,picks=" ".join(z[3:] for z in x.picks.split()),trigger=e.trigger)
   elif bool(fresh.loc[e.date,"fresh_stock_pools"]):
    reason="original_coverage";v=G[(G.date==e.date)&(G.group==e.group)&(G.gate==gate)]
    if len(v) and v.combined_clean.iloc[0]:
     x=T[(T.date==e.date)&(T.group==e.group)].iloc[0];assert v.fresh.iloc[0];owner="original"
     if v.old_clean.iloc[0]:f=src/"matrices"/x.file;h=x.sha
     else:
      j=J[(J.date==e.date)&(J.group==e.group)&(J.gate==gate)].iloc[0];f=reco/j.file;h=j.sha256
     event=SimpleNamespace(**{**x.to_dict(),"trigger":e.trigger})
   if f is not None:
    assert sha(f)==h
    if owner=="novel":
     with np.load(f) as x:fx=(x["dates"].tolist(),x["codes"].tolist(),x["bars"],x["observed"],x["strict" if gate=="strict" else "quality"],x["price"],x["reference"],x["active"],x["st"])
    else:fx=S.fixture_from_file(f,h)
    fixtures[e.date,gate]=fx;events[e.date,gate]=event;reason="eligible"
   F.append(dict(date=e.date,group=e.group,state=e.state,trigger=e.trigger,gate=gate,eligible=f is not None,reason=reason,owner=owner,sha=h))
 F=pd.DataFrame(F);F.to_csv(o/"frozen_coverage.csv",index=False);assert F[(F.gate=="regular")&F.eligible].date.nunique()>=30;assert F[(F.gate=="regular")&F.eligible&(F.owner=="novel")].date.nunique()>=21
 R=[];O=[];Sums=[];issues=[]
 for gate in ("regular","strict"):
  for cap in (30000,50000):
   for sc in ("normal","joint"):
    for cost in ("ETF","stock_matched"):
     for policy in ("stock_matched_calendar","ETF_matched_calendar","hybrid_matched_calendar","stock_novel_only","ETF_novel_only","hybrid_novel_only","ETF_unmatched_calendar","ETF_all_dates","cash"):
      cash=float(cap);peak=cash;dd=0.;rows=[]
      for e in E.itertuples():
       key=(e.date,gate);ok=key in fixtures;isnovel=ok and F[(F.date==e.date)&(F.gate==gate)].owner.iloc[0]=="novel";enter=(ok and policy in ("stock_matched_calendar","ETF_matched_calendar","hybrid_matched_calendar")) or (isnovel and policy in ("stock_novel_only","ETF_novel_only","hybrid_novel_only")) or (not ok and policy=="ETF_unmatched_calendar") or policy=="ETF_all_dates";before=cash;curve=np.asarray([cash]);b=[];fee=0.;asset="cash"
       if enter:
        if policy in ("stock_matched_calendar","stock_novel_only") or (policy in ("hybrid_matched_calendar","hybrid_novel_only") and e.mode=="dip"):
         v,b,d,i,c=S.run(fixtures[key],events[key],cash,sc,"base",actions,D);curve=np.asarray(v.pop("nav_curve"));issues.extend(i);fee=sum(z["fee"] for z in b);asset="stock"
        else:
         ev=SimpleNamespace(date=e.date,mode=e.mode,group=e.group,trigger=e.trigger);v,b,curve=K.replay(ev,e.trigger,cash,sc,cost,cl,adj,bars,act,q);curve=np.asarray(curve);fee=sum(z["fee"] for z in b);asset="ETF"
        assert v["settled"],(e.date,gate,policy);cash*=1+v["ret"];assert abs(curve[-1]-cash)<1e-5
        h=np.maximum.accumulate(np.r_[peak,curve]);dd=min(dd,float((np.r_[peak,curve]/h-1).min()));peak=max(peak,float(curve.max()))
        for z in b:z["gate"]=gate;z["initial_capital"]=cap;z["account_policy"]=policy;z["cost_model"]=cost;O.append(z)
       z=dict(date=e.date,gate=gate,capital=cap,scenario=sc,cost=cost,policy=policy,state=e.state,mode=e.mode,novel=isnovel,eligible=ok,entered=enter,asset=asset,ret=cash/before-1,start_cash=before,end_cash=cash,dd_so_far=dd,fees=fee,orders=len(b));R.append(z);rows.append(z)
      A=pd.DataFrame(rows);Sums.append(dict(gate=gate,capital=cap,scenario=sc,cost=cost,policy=policy,dates=len(A),active=int(A.entered.sum()),net=cash/cap-1,dd=dd,fees=A.fees.sum(),orders=A.orders.sum(),trim3=np.prod(1+np.sort(A.ret.to_numpy())[:-3])-1,recent_net=np.prod(1+A[A.date>="2024-01-01"].ret)-1))
 R=pd.DataFrame(R);O=pd.DataFrame(O);V=pd.DataFrame(Sums);R.to_csv(o/"event_paths.csv",index=False);O.to_csv(o/"orders.csv",index=False);V.to_csv(o/"summary.csv",index=False);pd.DataFrame(issues).to_csv(o/"issues.csv",index=False)
 proof=dict(events=len(E),eligible=F[F.eligible].groupby("gate").size().to_dict(),accounts=len(V),fills=len(O),issues=len(issues),schedule_sha=sha(o/"frozen_coverage.csv"),all_settled=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(V[(V.capital==30000)&(V.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


