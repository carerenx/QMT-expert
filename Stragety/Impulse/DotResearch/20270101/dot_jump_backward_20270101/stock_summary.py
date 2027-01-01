from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_jump_backward_20270101")
init=pd.read_csv(O/"stock_rounds.csv");am=pd.read_csv(O/"amended_rounds.csv");E=pd.read_csv(O/"events.csv");A=pd.read_csv(O/"stock_audit.csv")
assert len(init)==252 and len(am)==68 and len(E)==42
key=["group","start","pressure"]
Z=init[init.settled].copy();Z["basis"]="initial"
fix=am[am.basis=="tax_reserved"].copy()
assert fix.set_index(key).index.is_unique and set(fix.set_index(key).index)==set(init[~init.settled].set_index(key).index)
for r in fix.itertuples():
 orig=init[(init.group==r.group)&(init.start==r.start)&(init.pressure==r.pressure)].iloc[0]
 assert orig.picks==r.picks and orig.eligible==r.eligible
Z=pd.concat([Z,fix],ignore_index=True).merge(E[["day","strength","low_volume","score","threshold"]],left_on="start",right_on="day",validate="many_to_one")
assert len(Z)==252 and Z.set_index(key).index.is_unique
Z.to_csv(O/"stock_final_rounds.csv",index=False)
common=Z.groupby("start").settled.all();common=set(common[common].index)
paired=Z.groupby(["group","start"]).settled.all();paired=paired[paired].index
results=[];rng=np.random.default_rng(1012027)
for (g,p),W in Z.groupby(["group","pressure"]):
 for window in ["all","early","late","common"]:
  T=W if window=="all" else W[W.start<"2018-01-01"] if window=="early" else W[W.start>="2018-01-01"] if window=="late" else W[W.start.isin(common)]
  T=T.sort_values("start");Q=T[T.settled].copy();n=len(Q);N=len(T)
  for rule in ["strength","low_volume"]:
   r=Q.ret.to_numpy();keep=Q[rule].to_numpy(bool);k=int(keep.sum());delta=np.where(keep,r,0)-r
   skipped_unresolved=int((~T.settled&~T[rule]).sum());kept_unresolved=int((~T.settled&T[rule]).sum())
   y=Q.start.str[:4].to_numpy();draws=np.zeros(10000)
   for yy in np.unique(y):
    ix=np.flatnonzero(y==yy);kk=int(keep[ix].sum())
    for j in range(len(draws)):draws[j]+=r[rng.choice(ix,kk,replace=False)].sum()/n
   actual=(r*keep).mean();pct=(draws<actual-1e-12).mean()+.5*(abs(draws-actual)<=1e-12).mean()
   curve=np.r_[1,np.cumprod(1+r*keep)];base=np.r_[1,np.cumprod(1+r)]
   # circular 4-event blocks, pointwise paired differences conditional on settled dates
   starts=rng.integers(0,n,size=(10000,(n+3)//4));idx=(starts[:,:,None]+np.arange(4))%n
   block=delta[idx.reshape(10000,-1)[:,:n]].mean(axis=1);ci=np.quantile(block,[.025,.975])
   results.append(dict(group=g,pressure=p,period=window,rule=rule,scheduled=N,settled=n,kept=k,kept_unresolved=kept_unresolved,skipped_unresolved=skipped_unresolved,base=r.mean(),filtered=actual,delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else None,kept_mean=r[keep].mean() if k else None,skip_mean=r[~keep].mean() if k<n else None,year_random=draws.mean(),percentile=pct,ci_low=ci[0],ci_high=ci[1],base_compound=base[-1]-1,filter_compound=curve[-1]-1,base_event_dd=(base/np.maximum.accumulate(base)-1).min(),filter_event_dd=(curve/np.maximum.accumulate(curve)-1).min(),base_max_minute_dd=Q.dd.min(),filter_max_minute_dd=Q.loc[Q[rule],"dd"].min(),all42_known_delta_contribution=delta.sum()/N,unresolved_skip_return_break_even=delta.sum()/skipped_unresolved if skipped_unresolved else None))
S=pd.DataFrame(results);S.to_csv(O/"stock_final_summary.csv",index=False)
print("Common fully settled dates",len(common),"Total settled",int(Z.settled.sum()),"unsettled",int((~Z.settled).sum()))
print(S[(S.rule=="strength") & (S.pressure=="strict")][["group","period","scheduled","settled","kept","kept_unresolved","skipped_unresolved","base","filtered","delta","trim3","percentile","ci_low","ci_high","base_compound","filter_compound","base_max_minute_dd","filter_max_minute_dd"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print(S[(S.rule=="strength") & (S.pressure=="half") & (S.period=="all")][["group","settled","kept","base","filtered","delta","trim3","percentile","ci_low","ci_high"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print(S[(S.rule=="low_volume") & (S.period=="all")][["group","pressure","settled","kept","base","filtered","delta","trim3","percentile"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print(A.groupby("group").agg(n=("code","count"),complete=("complete","sum"),valid=("valid","sum"),matched=("daily_matched","sum"),reference_n=("daily_reference_n","sum"),mismatch=("mismatch","sum"),actions=("actions","sum")).to_string())
print("Missing paths",Z[~Z.settled][["group","start","pressure","strength","low_volume","ret_mark","unsold"]].to_string(index=False))
meta=dict(scheduled=len(Z),settled=int(Z.settled.sum()),unsettled=int((~Z.settled).sum()),common_dates=len(common),stocks=len(A),initial_fills=len(pd.read_csv(O/"stock_fills.csv")),initial_orders=len(pd.read_csv(O/"stock_orders.csv")),initial_unsettled=int((~init.settled).sum()),reference_matches=int(A.daily_matched.sum()),reference_n=int(A.daily_reference_n.sum()),stock_complete_days=int(A.complete.sum()),stock_valid_days=int(A.valid.sum()),actions=int(A.actions.sum()))
(O/"stock_final_audit.json").write_text(json.dumps(meta,indent=2),encoding="utf8");print(meta)
