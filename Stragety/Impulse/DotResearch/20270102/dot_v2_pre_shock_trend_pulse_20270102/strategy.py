"""Momentum-aligned vs countertrend acute pulses, prior regime excludes shock days."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def classify(T,A,D,older):
 rows=[]
 for e in T.itertuples():
  # Prior 60 sessions END BEFORE the 10/3-session impulse measurement.
  j=e.j-(10 if e.mode=="dip" else 3);end=D[j] if j>=0 else None
  # use prior independently verified adjusted daily history rescaled only via returns, not later values
  c=e.trigger
  if j<60:
   z=older[c].loc[:end] if end else pd.Series(dtype=float)
   # older history extends into 2020 June; require exact date alignment and only current/past values.
   if len(z)>60:
    tr=float(z.iloc[-1]/z.iloc[-61]-1);first=z.index[-61]
   else:tr=np.nan;first=""
  else:tr=float(A[c].iloc[j]/A[c].iloc[j-60]-1);first=D[j-60]
  state="unknown" if not np.isfinite(tr) else "countertrend" if (e.mode=="dip" and tr>0) or (e.mode=="jump" and tr<0) else "aligned" if tr!=0 else "flat"
  rows.append(dict(date=e.date,mode=e.mode,trigger=e.trigger,state=e.state,j=e.j,prior_end=end,prior_start=first,prior_trend=tr,regime=state))
 return pd.DataFrame(rows)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 src=r/"dot_v2_older_independent_source_20270102";Q=mod(src/"daily_proxy.py","older");data,older,actions,source_audit=Q.prepare(r,src);source_audit.to_csv(o/"older_daily_audit.csv",index=False)
 T=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});T=T[T.hold>0].sort_values("j")
 F=classify(T,adj,D,older);assert len(F)==79 and F.regime.isin(["countertrend","aligned","flat"]).all() and (F.prior_end<F.date).all();F.to_csv(o/"frozen_trend.csv",index=False)
 # prefix and future mutation tests. Current/future prices must not change any prior label.
 n=900;mut=adj.copy();mut.iloc[n:]*=1.2;pd.testing.assert_frame_equal(F[F.j<n].reset_index(drop=True),classify(T[T.j<n],mut,D,older),check_exact=True)
 M=mod(r/"dot_v2_full_state_etf_continuous_20270102"/"execution.py","exec");R=[];O=[];S=[];refs=[];same=[]
 for cap in (30000,50000):
  for sc in ("normal","joint"):
   ref=[]
   for e in F.itertuples():
    v,b,c=M.replay(SimpleNamespace(date=e.date,group=e.state,mode=e.mode,trigger=e.trigger),e.trigger,cap,sc,"ETF",cl,adj,bars,act,q);v["regime"]=e.regime;v["state"]=e.state;ref.append(v)
   H=pd.DataFrame(ref);assert H.settled.all();refs.append(H)
   for pol in ("all","countertrend","aligned","cash"):
    cash=float(cap);peak=cash;dd=0.;res=[]
    for e in F.itertuples():
     enter=pol=="all" or pol==e.regime;before=cash;b=[];fee=0.;exposure=0.
     if enter:
      v,b,c=M.replay(SimpleNamespace(date=e.date,group=e.state,mode=e.mode,trigger=e.trigger),e.trigger,cash,sc,"ETF",cl,adj,bars,act,q);assert v["settled"];cash*=1+v["ret"];c=np.asarray(c);assert abs(c[-1]-cash)<1e-5
      z=np.maximum.accumulate(np.r_[peak,c]);dd=min(dd,float((np.r_[peak,c]/z-1).min()));peak=max(peak,float(c.max()));fee=v["fees"];exposure=v["exposure_days"]
      for x in b:x["policy"]=pol;x["initial_capital"]=cap;O.append(x)
     x=dict(date=e.date,mode=e.mode,state=e.state,regime=e.regime,policy=pol,capital=cap,scenario=sc,entered=enter,ret=cash/before-1,start_cash=before,end_cash=cash,dd_so_far=dd,fees=fee,exposure_days=exposure,orders=len(b));R.append(x);res.append(x)
    A=pd.DataFrame(res);S.append(dict(policy=pol,capital=cap,scenario=sc,events=len(A),entered=int(A.entered.sum()),net=cash/cap-1,dd=dd,fees=A.fees.sum(),exposure=A.exposure_days.sum(),trim3=np.prod(1+np.sort(A.ret.to_numpy())[:-3])-1,recent_net=np.prod(1+A[A.date>="2024-01-01"].ret)-1))
    if pol in ("countertrend","aligned"):
     for mode,w in A.groupby("mode"):
      h=H[H["mode"]==mode];assert len(h)==len(w);n=int(w.entered.sum());x=h.ret.to_numpy();rng=np.random.default_rng(20270102);random=np.array([x[rng.choice(len(x),size=n,replace=False)].sum()/len(x) for _ in range(10000)])
      same.append(dict(policy=pol,capital=cap,scenario=sc,mode=mode,events=len(w),entered=n,actual=w.ret.mean(),random_mean=random.mean(),lo=np.quantile(random,.025),hi=np.quantile(random,.975)))
 P=pd.DataFrame(R);B=pd.DataFrame(O);S=pd.DataFrame(S);C=pd.DataFrame(same);H=pd.concat(refs)
 for n,v in [("reference",H),("event_paths",P),("orders",B),("summary",S),("same_active",C)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(events=len(F),accounts=len(S),fills=len(B),all_settled=True,prefix=True,freeze_sha=hashlib.sha256((o/"frozen_trend.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(F.groupby(["mode","regime"]).size());print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(C[(C.capital==30000)&(C.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


