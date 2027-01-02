"""Study491: exact additive log-return attribution of completed fixed macro cash-gate ledgers."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
STUDIES={
"470":("dot_v2_ppi_contrarian_independent_20270102","contrarian"),
"480":("dot_v2_m2_stable_rising_older_independent_20270102","m2"),
"485":("dot_v2_repo_segmentation_independent_20270102","joint"),
"487":("dot_v2_usdcny_fix_spot_stress_20270102","joint"),
"488":("dot_v2_repo_calendar_segmentation_20270102","joint"),
"490":("dot_v2_chinabond_credit_flight_20270102","joint")}
KEY=["source","offset","code","capital","slip"]
COLS=["date","nav","ret","qty","fees","gross_turn","source","offset","code","capital","slip","policy"]
PARTS=["cash_skip","held_no_trade","transition_trade","passive_unexposed"]
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1<<20),b""):h.update(b)
 return h.hexdigest()
def run_one(df,policy,num):
 out=[];episodes=[];maxerr=0.;pairrows=0
 for key,g in df.groupby(KEY):
  aa=g[g.policy==policy].sort_values("date").reset_index(drop=True)
  bb=g[g.policy=="passive"].sort_values("date").reset_index(drop=True)
  assert len(aa) and len(aa)==len(bb) and aa.date.equals(bb.date) and aa.date.is_unique
  cap=key[3];assert (aa.nav>0).all() and (bb.nav>0).all() and (aa.fees>=0).all() and (bb.fees>=0).all()
  def ledger(a):
   prev=a.nav.shift(1,fill_value=cap)
   net=np.log(a.nav/prev)
   assert np.max(abs(net-np.log1p(a.ret)))<1e-8
   # Identity for same actual marked holdings, without treating add-back as a new trading run.
   drag=np.log1p(a.fees/a.nav)
   gross=net+drag
   return net,drag,gross
  an,ad,ag=ledger(aa);bn,bd,bg=ledger(bb)
  rel=an-bn; gross=ag-bg; extra=ad-bd
  acur=aa.qty>0;aprev=acur.shift(1,fill_value=False);bcur=bb.qty>0;bprev=bcur.shift(1,fill_value=False)
  trans=(aa.gross_turn>1e-8)|(bb.gross_turn>1e-8)|(acur!=aprev)|(bcur!=bprev)
  part=np.select([trans,~(bcur&bprev),~acur&~aprev,acur&aprev],
                 ["transition_trade","passive_unexposed","cash_skip","held_no_trade"],default="FAIL")
  assert "FAIL" not in part
  d={**dict(zip(KEY,key)),"study":num,"policy":policy,"days":len(aa),"net_log_alpha":rel.sum(),"gross_log_alpha_fixed_path":gross.sum(),"fee_log_drag_extra":extra.sum(),
     "policy_return":aa.nav.iloc[-1]/cap-1,"passive_return":bb.nav.iloc[-1]/cap-1}
  for p in PARTS:
   m=part==p
   d.update({p+"_days":int(m.sum()),p+"_log_alpha":rel[m].sum(),p+"_gross_alpha":gross[m].sum(),p+"_extra_fee_drag":extra[m].sum(),p+"_passive_gross_log":bg[m].sum()})
  err=max(abs(rel.sum()-(gross.sum()-extra.sum())),abs(rel.sum()-sum(d[p+"_log_alpha"] for p in PARTS)),abs(rel.sum()-np.log(aa.nav.iloc[-1]/bb.nav.iloc[-1])))
  assert err<1e-8;maxerr=max(maxerr,err);pairrows+=len(aa)
  e=pd.DataFrame({"date":aa.date,"part":part,"net_alpha":rel,"passive_gross_log":bg})
  e["episode"]=(e.part!=e.part.shift()).cumsum()
  c=e[e.part=="cash_skip"].groupby("episode").agg(start=("date","first"),end=("date","last"),days=("date","size"),log_alpha=("net_alpha","sum"),passive_gross_log=("passive_gross_log","sum")).reset_index()
  d["cash_episodes"]=len(c);d["cash_episode_positive"]=int((c.log_alpha>0).sum());d["cash_skip_without_best3"]=c.log_alpha.sum()-c.log_alpha.nlargest(3).sum();d["cash_skip_without_worst3"]=c.log_alpha.sum()-c.log_alpha.nsmallest(3).sum()
  for x in c.to_dict("records"):episodes.append({**dict(zip(KEY,key)),"study":num,**x})
  out.append(d)
 return out,episodes,maxerr,pairrows
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 R=[];E=[];audit=[];err=0.;rows=0
 for num,(n,policy) in STUDIES.items():
  f=r/n/"daily.csv"; x=pd.read_csv(f,usecols=COLS,dtype={"date":str,"code":str});x=x[x.policy.isin([policy,"passive"])]
  y,e,z,k=run_one(x,policy,num);R.extend(y);E.extend(e);err=max(err,z);rows+=k;audit.append(dict(study=num,file=n+"/daily.csv",hash=sha(f),matched_pairs=len(y),paired_days=k,reconcile=z));print(num,len(y),k,flush=True)
 t=pd.DataFrame(R);t.to_csv(o/"attribution.csv",index=False);pd.DataFrame(E).to_csv(o/"cash_episodes.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
 metrics=["net_log_alpha","gross_log_alpha_fixed_path","fee_log_drag_extra"]+[p+s for p in PARTS for s in ("_days","_log_alpha","_gross_alpha","_extra_fee_drag","_passive_gross_log")]+["cash_episodes","cash_episode_positive","cash_skip_without_best3","cash_skip_without_worst3"]
 g=t.groupby(["study","source","code","capital","slip"])[metrics].median().reset_index();g.to_csv(o/"phase_medians.csv",index=False)
 q=t.groupby(["study","source"]).agg(pairs=("net_log_alpha","size"),negative_net=("net_log_alpha",lambda x:int((x<0).sum())),negative_fixed_path_gross=("gross_log_alpha_fixed_path",lambda x:int((x<0).sum())),negative_cash_skip=("cash_skip_log_alpha",lambda x:int((x<0).sum())),positive_fee_extra=("fee_log_drag_extra",lambda x:int((x>0).sum()))).reset_index();q.to_csv(o/"group_counts.csv",index=False)
 proof=dict(studies=len(STUDIES),pairs=len(t),paired_days=rows,max_reconcile=err,fee_addback_not_rerun=True,exposure_groups_ex_post_diagnostic_not_new_signal=True,overlapping_accounts_not_independent=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(q.to_string(index=False))
if __name__=="__main__":main()
