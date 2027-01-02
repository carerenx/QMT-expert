"""Freeze fresh prior-day PIT baseline rank for all distinct fresh dip events."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("k",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");M=np.load(r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();assert M["dates"].tolist()==D and M["codes"].tolist()==C
 Q=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv");Q=Q[Q["mode"]=="dip"];old=pd.read_csv(r/"dot_historical_constituent_target_freeze_20270102"/"events.csv")
 F=pd.read_csv(r/"dot_actual_constituent_freshness_gate_20270102"/"freshness_daily.csv");F=F[F.lag==1].set_index("date");di={d:i for i,d in enumerate(D)}
 m=module(r/"dot_v2_pit_impulse_selection_kernel_20270102"/"strategy.py");mem=M["membership"];prices={x:A[x] for x in ("close","preclose","trade","amount","st")};rows=[];events=[];skip=[]
 warm=r/"dot_v2_market_synchrony_warmup_source_20270102";W=sorted(json.loads((warm/"build_source_manifest.json").read_text()),key=lambda x:x["date"])[-20:];hist=[]
 for x in W:
  fp=warm/"raw"/(x["date"]+".csv");assert sha(fp)==x["sha"];v=pd.read_csv(fp,dtype={"code":str}).set_index("code").reindex(C);hist.append(v)
 prior={}
 for key,col in [("close","close"),("preclose","preclose"),("trade","tradestatus"),("amount","amount")]:
  ar=np.array([pd.to_numeric(v[col],errors="coerce").to_numpy(float) for v in hist]);prior[key]=np.concatenate([ar,prices[key]],axis=0)
 (o/"warmup_rank_manifest.json").write_text(json.dumps(W,indent=2))
 for e in Q.itertuples():
  if e.date in set(old.date):skip.append(dict(date=e.date,reason="original_date"));continue
  if not bool(F.loc[e.date,"fresh_stock_pools"]):skip.append(dict(date=e.date,reason="stale_members"));continue
  j=di[e.date];assert j==e.j
  group="hs300" if int(e.trigger)==510300 else "zz500";k=1 if group=="hs300" else 2;z=m.rank("dip",C,prior["close"][j:j+20],prior["preclose"][j:j+20],prior["trade"][j:j+20],prior["amount"][j:j+20],prices["preclose"][j],prices["st"][j],mem[j-1,:,k])
  events.append(dict(date=e.date,j=j,mode="dip",group=group,state_pool=group,trigger=str(e.trigger),hold=12,signal10=e.signal10,cohort=e.state,fresh=True,rank_count=len(z)))
  for q in z:rows.append(dict(date=e.date,group=group,mode="dip",rank=q["rank"],symbol=q["code"],code=q["code"][3:],score=q["score"],ref=q["ref"],prior20_amount=q["prior20_amount"]))
 R=pd.DataFrame(rows);T=pd.DataFrame(events);R.to_csv(o/"rank_freeze.csv",index=False);T.to_csv(o/"event_freeze.csv",index=False);pd.DataFrame(skip).to_csv(o/"skipped_dates.csv",index=False);res=dict(events=len(T),ranks=len(R),skipped=len(skip),rank_sha=sha(o/"rank_freeze.csv"),event_sha=sha(o/"event_freeze.csv"));(o/"freeze.json").write_text(json.dumps(res,indent=2));print(res)
if __name__=="__main__":main()



