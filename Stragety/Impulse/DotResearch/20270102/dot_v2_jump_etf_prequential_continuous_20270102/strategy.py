"""Continuous ETF jump account, strictly prequential state allocation (historical)."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def plan(R):
 out=[]
 for e in R.itertuples():
  prev=R[(R.j+8<e.j)&R.settled];own=prev[prev.state==e.state];cnt=len(prev);scnt=len(own)
  pool=float(prev.ret.mean()) if cnt else np.nan
  score=(float(own.ret.sum())+4*pool)/(scnt+4) if cnt else np.nan
  valid=cnt>=6
  out.append(dict(date=e.date,j=e.j,state=e.state,trigger=e.trigger,train_n=cnt,own_n=scnt,pooled_est=pool,state_est=score,all_after6=valid,pool_mean=bool(valid and pool>0),state_mean=bool(valid and scnt>=3 and score>0)))
 return pd.DataFrame(out)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 M=mod(o/"execution.py","exec");T=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});T=T[T["mode"]=="jump"].sort_values("j");assert T.date.nunique()==41 and (T.j.diff().dropna()>8).all();T.to_csv(o/"frozen_events.csv",index=False);refs=[];choices=[];paths=[];orders=[];summary=[];rng=np.random.default_rng(20270102);same=[]
 for cap in (30000,50000):
  for sc in ("normal","joint"):
   rows=[]
   for e in T.itertuples():
    ev=SimpleNamespace(date=e.date,group=e.state,mode="jump",trigger=e.trigger);v,b,c=M.replay(ev,e.trigger,cap,sc,"ETF",cl,adj,bars,act,q);v["j"]=e.j;v["state"]=e.state;v["trigger"]=e.trigger;rows.append(v)
   R=pd.DataFrame(rows);assert R.settled.all();refs.append(R);C=plan(R);cut=R.j.iloc[20];mut=R.copy();mut.loc[mut.j>=cut,"ret"]+=1;pd.testing.assert_frame_equal(C[C.j<=cut],plan(mut)[lambda v:v.j<=cut]);pd.testing.assert_frame_equal(C[C.j<=cut],plan(R[R.j<=cut]));C["capital"]=cap;C["scenario"]=sc;choices.append(C.copy())
   for pol in ("all","all_after6","pool_mean","state_mean","cash"):
    cash=float(cap);peak=cash;dd=0.;retlist=[]
    for e in C.itertuples():
     before=cash;enter=pol=="all" or (pol!="cash" and bool(getattr(e,pol)));v0={}
     if enter:
      ev=SimpleNamespace(date=e.date,group=e.state,mode="jump",trigger=e.trigger);v,b,c=M.replay(ev,e.trigger,cash,sc,"ETF",cl,adj,bars,act,q)
      assert v["settled"],(pol,e.date);cash*=1+v["ret"];c=np.asarray(c);assert abs(c[-1]-cash)<1e-6,(c[-1],cash)
      highs=np.maximum.accumulate(np.r_[peak,c]);dd=min(dd,float((np.r_[peak,c]/highs-1).min()));peak=max(peak,float(c.max()))
      for x in b:x["policy"]=pol;x["initial_capital"]=cap;orders.append(x)
      v0=dict(trades=v["orders"],exposure_days=v["exposure_days"],fees=v["fees"])
     else:v0=dict(trades=0,exposure_days=0.,fees=0.)
     z=dict(date=e.date,policy=pol,capital=cap,scenario=sc,state=e.state,entered=enter,start_cash=before,end_cash=cash,ret=cash/before-1,drawdown=cash/peak-1,dd_so_far=dd,**v0);paths.append(z);retlist.append(z)
    g=pd.DataFrame(retlist);summary.append(dict(policy=pol,capital=cap,scenario=sc,dates=len(g),entered=int(g.entered.sum()),net=cash/cap-1,dd=dd,fees=g.fees.sum(),exposure_days=g.exposure_days.sum(),mean=g.ret.mean(),trim3=np.sort(g.ret.to_numpy())[:-3].mean(),recent_net=np.prod(1+g[g.date>="2024-01-01"].ret)-1))
    if pol in ("pool_mean","state_mean"):
     h=R[R.date.isin(C[C.all_after6].date)];n=int(g.entered.sum());x=h.ret.to_numpy();assert n<=len(x)
     z=np.array([x[rng.choice(len(x),size=n,replace=False)].sum()/len(x) for _ in range(10000)]) if n else np.zeros(10000)
     same.append(dict(policy=pol,capital=cap,scenario=sc,eligible=len(x),entered=n,matched_random_mean=z.mean(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),actual_mean=g[g.date.isin(h.date)].ret.mean()))
 P=pd.DataFrame(paths);O=pd.DataFrame(orders);S=pd.DataFrame(summary);Q=pd.DataFrame(same)
 for n,v in [("reference",pd.concat(refs)),("choices",pd.concat(choices)),("event_paths",P),("orders",O),("summary",S),("same_active",Q)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(events=len(T),accounts=len(S),weekly_ref=len(pd.concat(refs)),fills=len(O),all_settled=True,prefix_and_mutation=True,freeze_sha=hashlib.sha256((o/"frozen_events.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(Q[(Q.capital==30000)&(Q.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

