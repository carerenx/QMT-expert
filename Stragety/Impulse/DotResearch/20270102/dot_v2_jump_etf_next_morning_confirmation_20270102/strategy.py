"""Independent 10am t+1 market continuation before ETF entry, fixed original exit."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 M=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=M.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 A=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});A=A[A["mode"]=="jump"];A=A[["date","j","trigger","state","mode"]].assign(calendar="isolated")
 B=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");B=B[(B["mode"]=="jump")&(B.group==B.state_pool)].copy();B["j"]=B.date.map(di);B["trigger"]="510300";B["state"]=B.group;B=B[["date","j","trigger","state","mode"]].assign(calendar="original")
 T=pd.concat([A,B],ignore_index=True)
 def quote(c,j):
  div,split,_=act[c].get(D[j],(0.,1.,None));ref=(cl[c].iloc[j-1]-div)/split;b=bars[c][j,5]
  ok=q[c][j] and np.isfinite(b).all() and b[3]>0 and b[4]>0 and ref>0
  return adj[c].iloc[j-1]*b[3]/ref if ok else np.nan
 T["signal"]=[quote(e.trigger,e.j) for e in T.itertuples()];T["next_signal"]=[quote(e.trigger,e.j+1) for e in T.itertuples()];T["known"]=T.signal.notna()&T.next_signal.notna();T["confirmed"]=T.known&(T.next_signal>T.signal+1e-12);T["decision_date"]=[D[j+1] for j in T.j];assert (T.decision_date>T.date).all();T.to_csv(o/"frozen_confirmations.csv",index=False)
 m=mod(o/"execution.py","exec");R=[];O=[];exact=0
 old=pd.read_csv(r/"dot_v2_intraday_dispersion_asset_choice_20270102"/"etf_paths.csv",dtype={"code":str})
 for e in T.itertuples():
  for code in ("510300","510500"):
   for cap in (30000,50000):
    for sc in ("normal","joint"):
     for policy in ("original","delay_all","confirmed_delay"):
      v,b=m.replay(SimpleNamespace(date=e.date,mode="jump",group=e.state,trigger=e.trigger),code,cap,sc,"ETF",cl,adj,bars,act,q,entry_offset=int(policy!="original"),enabled=bool(e.confirmed) if policy=="confirmed_delay" else True)
      v["calendar"]=e.calendar;v["state"]=e.state;v["policy"]=policy;v["confirmed"]=e.confirmed;v["known"]=e.known
      for x in b:x["calendar"]=e.calendar;x["policy"]=policy
      if e.calendar=="original" and policy=="original":
       check=old[(old.date==e.date)&(old.code==code)&(old.capital==cap)&(old.scenario==sc)&(old.cost=="ETF")]
       if len(check):
        assert len(check)==1 and abs(v["ret"]-check.ret.iloc[0])<1e-10;exact+=1
      R.append(v);O.extend(b)
 R=pd.DataFrame(R);O=pd.DataFrame(O);R.to_csv(o/"results.csv",index=False);O.to_csv(o/"orders.csv",index=False)
 K=["date","calendar","state","code","capital","scenario","confirmed","known"];W=R[R.settled].pivot(index=K,columns="policy",values="ret").dropna().reset_index();W.to_csv(o/"paired.csv",index=False);S=[]
 for k,w in W.groupby(["calendar","code","capital","scenario"]):
  for pe,g in [("all",w),("2024+",w[w.date>="2024-01-01"])]:
   if not len(g):continue
   for sub,v in [("all",g),*list(g.groupby("state"))]:
    for control in ("original","delay_all"):
     x=(v.confirmed_delay-v[control]).to_numpy();n=len(x);b=pd.DataFrame(dict(block=[di[d]//60 for d in v.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=b[rng.integers(0,len(b),(10000,len(b)))].sum(1);z=z[:,0]/z[:,1]
     S.append(dict(calendar=k[0],code=k[1],capital=k[2],scenario=k[3],period=pe,state=sub,control=control,dates=n,entered=int(v.confirmed.sum()),original=v.original.mean(),delay_all=v.delay_all.mean(),filtered=v.confirmed_delay.mean(),same_active=v.delay_all.mean()*v.confirmed.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(events=len(T),confirmed=int(T.confirmed.sum()),known=int(T.known.sum()),paths=len(R),settled=int(R.settled.sum()),fills=len(O),baseline_exact=exact,ledger_error=float(R.max_error.max()),freeze_sha=hashlib.sha256((o/"frozen_confirmations.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period=="all")&(S.state=="all")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

