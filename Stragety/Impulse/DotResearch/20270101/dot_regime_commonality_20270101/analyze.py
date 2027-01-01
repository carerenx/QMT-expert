from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_commonality_20270101")
S=pd.read_csv(O/"daily_states.csv");Q=pd.read_csv(O/"state_candidates.csv");A=json.loads((O/"audit.json").read_text())
S=S[S.day>=A["first"]].copy();G=sorted(S.group.unique());T=sorted(S.day.unique());assert len(G)==7 and len(S)==9401 and len(Q)==2*len(S)
# Add paired direction outcomes to state data, preserving one row/date/group.
cols=["wide","wide_alpha","wide_etf","basket","basket_alpha","basket_etf","fraction","selected","cap","complete_cap"]
# Current Q names: state is new; state_prior is old. Fields from prior frozen candidate ledger.
W=Q[Q.direction==1][["group","day"]+cols].rename(columns={x:x+"_m" for x in cols})
V=Q[Q.direction==-1][["group","day"]+cols].rename(columns={x:x+"_r" for x in cols})
D=S.merge(W,on=["group","day"],validate="one_to_one").merge(V,on=["group","day"],validate="one_to_one")
et=Q[Q.direction==1][["group","day","etf_fwd","peerpool"]];D=D.merge(et,on=["group","day"],validate="one_to_one");assert len(D)==len(S)
D["sector_spread"]=D.wide_m-D.wide_r;D["abs_spread"]=D.sector_spread.abs()
D["period"]=np.where(D.day<"2024-01-01","early","late")
# Cluster date rows and preserve group-state dependence.
contrasts=[("common_vs_low_R2","future_r2",lambda z:z.hi_common,lambda z:~z.hi_common),("sys_vs_struct_R2","future_r2",lambda z:z.regime=="systemic",lambda z:z.regime=="structural"),("struct_vs_quiet_disp","future_disp",lambda z:z.regime=="structural",lambda z:z.regime=="quiet"),("struct_vs_sys_disp","future_disp",lambda z:z.regime=="structural",lambda z:z.regime=="systemic"),("sys_vs_struct_vol","future_etf_vol",lambda z:z.regime=="systemic",lambda z:z.regime=="structural"),("struct_vs_sys_abs_spread","abs_spread",lambda z:z.regime=="structural",lambda z:z.regime=="systemic"),("struct_vs_sys_momentum_alpha","wide_alpha_m",lambda z:z.regime=="structural",lambda z:z.regime=="systemic"),("struct_vs_sys_reversal_alpha","wide_alpha_r",lambda z:z.regime=="structural",lambda z:z.regime=="systemic")]
effect=[];group_effect=[]
for per in ["all","early","late"]:
 U=D if per=="all" else D[D.end<"2024-01-01"] if per=="early" else D[D.day>="2024-01-01"]
 ds=sorted(U.day.unique());n=len(ds);rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"commonality/{per}".encode()).digest()[:8],"little"))
 starts=rng.integers(0,n,size=(10000,(n+19)//20));rem=n%20
 def bsum(a,k): return sum(np.roll(a,-j,axis=0) for j in range(k))
 def draw(a):
  return bsum(a,20)[starts[:,:-1]].sum(axis=1)+bsum(a,rem)[starts[:,-1]] if rem else bsum(a,20)[starts].sum(axis=1)
 def piv(a):return a.pivot(index="day",columns="group",values="val").reindex(index=ds,columns=G).to_numpy()
 for label,key,f,b in contrasts:
  a=piv(U.assign(val=U[key]));m=piv(U.assign(val=f(U).astype(float)));z=piv(U.assign(val=b(U).astype(float)))
  assert np.isfinite(a).all() and (m.sum(0)>0).all() and (z.sum(0)>0).all()
  am=(a*m).sum(0)/m.sum(0);az=(a*z).sum(0)/z.sum(0);delta=am-az
  c1=draw(m);c2=draw(z);u=np.divide(draw(a*m),c1,out=np.full_like(c1,np.nan),where=c1>0);v=np.divide(draw(a*z),c2,out=np.full_like(c2,np.nan),where=c2>0)
  ci=np.nanquantile(np.nanmean(u-v,axis=1),[.025,.975])
  effect.append(dict(period=per,contrast=label,dates=n,group_n=7,n_first=int(m.sum()),n_second=int(z.sum()),first=float(am.mean()),second=float(az.mean()),delta=float(delta.mean()),ci_low=ci[0],ci_high=ci[1],positive_groups=int((delta>0).sum())))
  for j,g in enumerate(G):group_effect.append(dict(period=per,contrast=label,group=g,first=am[j],second=az[j],delta=delta[j]))
E=pd.DataFrame(effect);E.to_csv(O/"measurement_effect.csv",index=False);pd.DataFrame(group_effect).to_csv(O/"measurement_groups.csv",index=False)
# State spans, censor edges, no future duration used in any decision.
spells=[]
for g,W in D.groupby("group"):
 W=W.sort_values("i");p=(W.regime!=W.regime.shift()).cumsum()
 for _,x in W.groupby(p):
  spells.append(dict(group=g,regime=x.regime.iloc[0],start=x.day.iloc[0],end=x.day.iloc[-1],length=len(x),censored=x.i.iloc[0]==W.i.iloc[0] or x.i.iloc[-1]==W.i.iloc[-1]))
SS=pd.DataFrame(spells);SS.to_csv(O/"spells.csv",index=False)
P=SS[~SS.censored].groupby(["group","regime"]).length.agg(["count","median","mean"]).reset_index()
P.to_csv(O/"spell_summary.csv",index=False)
# Fixed independent clocks, plus continuous admitted opportunities.
policies=["all_etf","all_mom","all_rev","sys_up_etf","struct_mom","struct_rev","hybrid_mom","hybrid_rev","hybrid_wide_m","hybrid_wide_r"]
evalrows=[];cond=[];schedule_rows=[]
for g,U in D.groupby("group"):
 U=U.sort_values("i");first=int(U.i.min());adm=[];free=-1
 for x in U.itertuples():
  if x.i>=free and x.state in ("sys_up","structural"):adm.append(x.i);free=x.i+10
 assert all(np.diff(adm)>=10)
 for clock,ix in [("base",list(range(first,int(U.i.max())+1,10))),("shift5",list(range(first+5,int(U.i.max())+1,10))),("admitted",adm)]:
  W=U[U.i.isin(ix)].copy();assert (W.i.diff().dropna()>=10).all()
  for x in W.itertuples():
   et=x.etf_fwd-.002;pool=x.peerpool-.006
   schedule_rows.append(dict(group=g,clock=clock,day=x.day,end=x.end,state=x.state,regime=x.regime,i=x.i))
   for method in policies:
    state=x.state;direction=1 if method.endswith("_m") or method.endswith("mom") else -1
    action="C"
    if method=="all_etf":action="ETF"
    elif method in ("all_mom","all_rev"):action="M" if direction==1 else "R"
    elif method=="sys_up_etf":action="ETF" if state=="sys_up" else "C"
    elif method.startswith("struct_"):action=("M" if direction==1 else "R") if state=="structural" else "C"
    elif method.startswith("hybrid_"):
     action="ETF" if state=="sys_up" else ("WM" if direction==1 else "WR") if state=="structural" and "wide" in method else ("M" if direction==1 else "R") if state=="structural" else "C"
    # calculate same date/exposure matched ETF for all rows. Pure sector proxy full exposure, not implemented.
    frac=1. if action in ("ETF","WM","WR") else x.fraction_m if action=="M" else x.fraction_r if action=="R" else 0.
    net=et if action=="ETF" else x.basket_m if action=="M" else x.basket_r if action=="R" else x.wide_m if action=="WM" else x.wide_r if action=="WR" else 0.
    cap=x.cap_m if action=="M" else x.cap_r if action=="R" else 0;seats=x.selected_m if action=="M" else x.selected_r if action=="R" else 0
    evalrows.append(dict(group=g,clock=clock,day=x.day,end=x.end,i=x.i,state=state,policy=method,action=action,frac=frac,net=net,matched_etf=et*frac,matched_pool=pool*frac,cap=cap,seats=seats,theory=action in ("WM","WR"),etf=et,unit_m=x.basket_m/x.fraction_m if x.fraction_m>0 else 0.,unit_r=x.basket_r/x.fraction_r if x.fraction_r>0 else 0.,wide_m=x.wide_m,wide_r=x.wide_r))
  for per,U0 in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
   for st,x in U0.groupby("state"):
    cond.append(dict(group=g,clock=clock,period=per,state=st,n=len(x),etf=(x.etf_fwd-.002).mean(),wide_m=x.wide_m.mean(),wide_r=x.wide_r.mean(),wide_alpha_m=x.wide_alpha_m.mean(),wide_alpha_r=x.wide_alpha_r.mean(),basket_m=x.basket_m.mean(),basket_r=x.basket_r.mean(),basket_etf_m=x.basket_etf_m.mean(),basket_etf_r=x.basket_etf_r.mean(),abs_spread=x.abs_spread.mean(),future_r2=x.future_r2.mean(),future_disp=x.future_disp.mean()))
F=pd.DataFrame(evalrows);F.to_csv(O/"policy_paths.csv",index=False);pd.DataFrame(cond).to_csv(O/"conditional.csv",index=False);pd.DataFrame(schedule_rows).to_csv(O/"schedules.csv",index=False)
out=[]
for (g,clock,policy),W in F.groupby(["group","clock","policy"]):
 for per,X in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  X=X.sort_values("i");n=len(X);a=X.net.to_numpy();fra=X.frac.to_numpy();on=fra>0;act=X.action.to_numpy();et=X.matched_etf.to_numpy();dif=a-et
  rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"statepolicy/{g}/{clock}/{policy}/{per}".encode()).digest()[:8],"little"));draws=np.zeros(5000);yr=X.day.str[:4].to_numpy()
  for y in np.unique(yr):
   ix=np.flatnonzero(yr==y);p=rng.random((5000,len(ix))).argsort(axis=1);aa=act[ix][p];ff=fra[ix][p]
   vals=np.where(aa=="ETF",X.etf.to_numpy()[ix][None,:],np.where(aa=="M",X.unit_m.to_numpy()[ix][None,:],np.where(aa=="R",X.unit_r.to_numpy()[ix][None,:],np.where(aa=="WM",X.wide_m.to_numpy()[ix][None,:],np.where(aa=="WR",X.wide_r.to_numpy()[ix][None,:],0.)))))
   draws+=(vals*ff).sum(axis=1)/n
  eq=np.r_[1,np.cumprod(1+a)];ref=np.r_[1,np.cumprod(1+et)]
  out.append(dict(group=g,clock=clock,policy=policy,period=per,n=n,invested=int(on.sum()),fraction=fra.mean(),net=a.mean(),etf_excess=dif.mean(),trim3_etf=np.sort(dif)[:-3].mean(),pool_excess=(a-X.matched_pool.to_numpy()).mean(),trim3_net=np.sort(a)[:-3].mean(),random=draws.mean(),percentile=(draws<a.mean()-1e-12).mean()+.5*(abs(draws-a.mean())<=1e-12).mean(),dd=(eq/np.maximum.accumulate(eq)-1).min(),matched_etf_dd=(ref/np.maximum.accumulate(ref)-1).min(),compound=eq[-1]-1,stock_seats=int(X.seats.sum()),stock_cap=float(X.cap.sum()/X.seats.sum()) if X.seats.sum()>0 else None))
Z=pd.DataFrame(out);Z.to_csv(O/"policy_summary.csv",index=False)
AG=Z.groupby(["clock","period","policy"],as_index=False).agg(n=("n","mean"),invested=("invested","mean"),net=("net","mean"),etf_excess=("etf_excess","mean"),trim3_etf=("trim3_etf","mean"),trim3_net=("trim3_net","mean"),positive=("net",lambda x:int((x>0).sum())),frac=("fraction","mean"),pct=("percentile","mean"),cap=("stock_cap","mean"),dd=("dd","mean"))
AG.to_csv(O/"aggregate.csv",index=False)
gate={}
for method in ["struct_mom","struct_rev","hybrid_mom","hybrid_rev"]:
 q=Z[Z.policy.eq(method)&Z.clock.isin(["base","shift5"])&Z.period.isin(["early","late"])]
 passed=[]
 for g,W in q.groupby("group"):
  if ((W.invested>=10)&(W.net>0)&(W.trim3_etf>0)&(W.net>W.random)&(W.stock_cap>=.8)).all():passed.append(g)
 gate[method]=dict(groups=passed,pass_gate=len(passed)>=5)
(O/"result.json").write_text(json.dumps(dict(paths=len(F),gate=gate),indent=2),encoding="utf8")
print("MEASUREMENT (percent scaling)",E.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print("SPELL",P.groupby("regime").agg(n=("count","sum"),median=("median","mean"),mean=("mean","mean")).to_string(),flush=True)
print("LATEST POLICY",AG[(AG.period=="late")&AG.policy.isin(["all_etf","sys_up_etf","struct_mom","struct_rev","hybrid_mom","hybrid_rev","hybrid_wide_m","hybrid_wide_r"])].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print("GATE",gate,flush=True)
