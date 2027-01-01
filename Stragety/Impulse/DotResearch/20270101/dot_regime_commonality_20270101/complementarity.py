from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_commonality_20270101")
rows=[];paths=[]
for classifier,folder in [("ETF",O),("EW",O/"equal_factor"),("SYNC",O/"group_sync")]:
 Q=pd.read_csv(folder/"state_candidates.csv");sched=pd.read_csv(folder/"schedules.csv");assert len(Q)==18802
 for (g,clock),cal in sched.groupby(["group","clock"]):
  W=Q[(Q.group==g)&Q.day.isin(cal.day)].copy()
  T=W[((W.state_prior=="M")&(W.direction==-1))|((W.state_prior=="R")&(W.direction==1))|((W.state_prior=="C")&(W.direction==1))].sort_values("i")
  assert len(T)==len(cal)
  old=T.state_prior.to_numpy();region=T.state.to_numpy();hi=T.hi_disp.to_numpy();on=old!="C";base=np.where(on,T.basket,0);frac0=np.where(on,T.fraction,0);etf=T.etf_fwd.to_numpy()-.002
  for policy in ["style_base","struct_style","dispersion_style","hybrid_style"]:
   active=on if policy=="style_base" else on&hi if policy=="dispersion_style" else on&(region=="structural")
   useetf=(region=="sys_up") if policy=="hybrid_style" else np.zeros(len(T),bool)
   frac=np.where(useetf,1,np.where(active,T.fraction,0))
   net=np.where(useetf,etf,np.where(active,T.basket,0));matched=etf*frac;d=net-matched
   for j,x in enumerate(T.itertuples()):
    paths.append(dict(classifier=classifier,clock=clock,group=g,day=x.day,end=x.end,style=x.state_prior,state=x.state,policy=policy,active=bool(active[j]),etf=bool(useetf[j]),fraction=frac[j],net=net[j],matched_etf=matched[j],base=base[j]))
   for period,mask in [("all",np.ones(len(T),bool)),("early",T.end.to_numpy()<"2024-01-01"),("late",T.day.to_numpy()>="2024-01-01")]:
    z=np.flatnonzero(mask);n=len(z);a=net[z];b=base[z];df=d[z];act=active[z];et=useetf[z];f=frac[z]
    rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"complement/{classifier}/{g}/{clock}/{policy}/{period}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
    # Filtered style only: random matched exact year, original style, selected count among same schedule baseline active opportunities.
    # ETF legs of hybrid are left fixed. Exclude ETF dates from candidate pool so they cannot overlap.
    yr=T.day.str[:4].to_numpy();base_allowed=on&~useetf
    for y in np.unique(yr[z]):
     for s in ["M","R"]:
      ix=z[(yr[z]==y)&(old[z]==s)&base_allowed[z]];k=int(active[ix].sum())
      if k:
       order=rng.random((5000,len(ix))).argsort(axis=1)[:,:k];dr+=T.basket.to_numpy()[ix][order].sum(1)/n
    dr+=float(np.where(useetf[z],etf[z],0).sum()/n)
    eq=np.r_[1,np.cumprod(1+a)];cap=int(T.cap.to_numpy()[z][act].sum());sel=int(T.selected.to_numpy()[z][act].sum())
    rows.append(dict(classifier=classifier,clock=clock,group=g,policy=policy,period=period,n=n,invested=int((f>0).sum()),fraction=f.mean(),net=a.mean(),ETF_alpha=df.mean(),trim3_ETF=np.sort(df)[:-3].mean(),vs_style=(a-b).mean(),trim3_vs_style=np.sort(a-b)[:-3].mean(),random=dr.mean(),pct=(dr<a.mean()-1e-12).mean()+.5*(abs(dr-a.mean())<=1e-12).mean(),dd=(eq/np.maximum.accumulate(eq)-1).min(),cap=cap/sel if sel else np.nan))
X=pd.DataFrame(rows);X.to_csv(O/"complementarity_summary.csv",index=False);pd.DataFrame(paths).to_csv(O/"complementarity_paths.csv",index=False)
A=X.groupby(["classifier","clock","period","policy"],as_index=False).agg(net=("net","mean"),ETF_alpha=("ETF_alpha","mean"),trim3_ETF=("trim3_ETF","mean"),vs_style=("vs_style","mean"),trim3_vs_style=("trim3_vs_style","mean"),pct=("pct","mean"),fraction=("fraction","mean"),positive=("net",lambda x:int((x>0).sum())),cap=("cap","mean"),dd=("dd","mean"))
A.to_csv(O/"complementarity_aggregate.csv",index=False)
print(A[A.period.eq("late")&A.policy.ne("style_base")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
