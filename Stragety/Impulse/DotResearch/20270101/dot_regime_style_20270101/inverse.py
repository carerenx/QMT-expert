from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_style_20270101")
rows=[];effects=[];details=[];drows=[]
def rng_for(*x):return np.random.default_rng(int.from_bytes(hashlib.sha256("/".join(map(str,x)).encode()).digest()[:8],"little"))
def contrast(r,l):
 a=r[l=="R"];b=r[l=="M"]
 return a.mean()-b.mean() if len(a) and len(b) else np.nan
for sched,folder in [("base",O),("shift5",O/"shift5")]:
 A=pd.read_csv(folder/"factor_paths.csv");S=pd.read_csv(folder/"states.csv");assert len(A)==len(S)*7 and A.groupby("j").size().eq(7).all()
 for rotate in [False,True]:
  scope="rotated" if rotate else "heldout"
  source=["original","C"] if rotate else ["V84","peer72"];target=["V84","peer72"] if rotate else ["original","E","F","C","D"];assert not set(source)&set(target)
  c=A[A.group.isin(source)].pivot(index="j",columns="group",values="corr")
  tag=np.where((c>0).all(axis=1),"M",np.where((c<0).all(axis=1),"R","C"))
  s=S.copy();s["style"]=tag;s=s[s.payoff.ne("W")]
  B=A[A.group.isin(target)].merge(s[["j","style","market"]],on="j",validate="many_to_one");B["period"]=np.where(B.start<"2024-01-01","early","late")
  for per,Q in [("all",B),("early",B[B.period=="early"]),("late",B[B.period=="late"])]:
   P=Q.assign(spread=Q.momentum-Q.reversal).groupby(["j","start","style"],as_index=False).spread.mean().sort_values("j")
   r=P.spread.to_numpy();l=P["style"].to_numpy();yr=P.start.str[:4].to_numpy();n=len(P)
   rr=contrast(r,l);rng=rng_for(sched,scope,per,"effect");draws=[]
   for t in range(10000):
    z=l.copy()
    for y in np.unique(yr):
     ix=np.flatnonzero((yr==y)&(l!="C"));z[ix]=rng.permutation(l[ix])
    draws.append(contrast(r,z))
   idx=((rng.integers(0,n,size=(10000,(n+3)//4))[:,:,None]+np.arange(4))%n).reshape(10000,-1)[:,:n]
   boot=np.array([contrast(r[i],l[i]) for i in idx]);ci=np.nanquantile(boot,[.025,.975])
   loo={y:float(contrast(r[yr!=y],l[yr!=y])) for y in np.unique(yr)}
   effects.append(dict(schedule=sched,scope=scope,period=per,n=n,persist=int((l=="M").sum()),rotate=int((l=="R").sum()),spread_persist=r[l=="M"].mean(),spread_rotate=r[l=="R"].mean(),contrast=rr,ci_low=ci[0],ci_high=ci[1],year_perm_percentile=np.mean(np.array(draws)<rr),leave_year_min=min(loo.values()),leave_year_max=max(loo.values())))
   if per=="all":
    for x in P.itertuples():drows.append(dict(schedule=sched,scope=scope,**x._asdict()))
   for g,T in Q.groupby("group"):
    T=T.sort_values("j")
    for cost in [.003,.006]:
     m=T.momentum.to_numpy()-cost;rev=T.reversal.to_numpy()-cost;wh=T.whole.to_numpy()-cost
     for policy in ["inverse","inverse_risk"]:
      ch=np.where(T["style"]=="M","R",np.where(T["style"]=="R","M","C"))
      if policy=="inverse_risk":ch=np.where(T.market=="bear","C",ch)
      on=ch!="C";net=np.where(ch=="M",m,np.where(ch=="R",rev,0));delta=net-wh*on
      yr=T.start.str[:4].to_numpy();n=len(T);rng=rng_for(sched,scope,g,per,cost,policy);dr=np.zeros(5000)
      for y in np.unique(yr):
       ix=np.flatnonzero(yr==y);z=rng.random((5000,len(ix))).argsort(axis=1);sh=ch[ix][z]
       dr+=np.where(sh=="M",m[ix][None,:],np.where(sh=="R",rev[ix][None,:],0)).sum(axis=1)/n
      pct=(dr<net.mean()-1e-12).mean()+.5*(abs(dr-net.mean())<=1e-12).mean()
      eq=np.r_[1,np.cumprod(1+net)];bm=np.r_[1,np.cumprod(1+m)]
      caps=np.where(ch=="M",T.mom_cap,np.where(ch=="R",T.rev_cap,0));row=dict(schedule=sched,scope=scope,group=g,period=per,cost=cost,policy=policy,n=n,invested=int(on.sum()),mom=int((ch=="M").sum()),rev=int((ch=="R").sum()),mean=net.mean(),net_invested=net[on].mean() if on.any() else None,vs_whole=delta.mean(),trim3=np.sort(delta)[:-3].mean(),vs_same_m=(net-m*on).mean(),vs_same_r=(net-rev*on).mean(),random=dr.mean(),percentile=pct,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),base_m_dd=(bm/np.maximum.accumulate(bm)-1).min(),complete_cap=int(((caps==5)&on).sum()))
      rows.append(row)
      if per=="all" and cost==.006 and policy=="inverse":
       for j,x in enumerate(T.itertuples()):details.append(dict(schedule=sched,scope=scope,group=g,start=x.start,end=x.end,style=x.style,market=x.market,choice=ch[j],momentum=m[j],reversal=rev[j],net=net[j],whole=wh[j],cap=caps[j]))
E=pd.DataFrame(effects);X=pd.DataFrame(rows);E.to_csv(O/"inverse_effect.csv",index=False);X.to_csv(O/"inverse_summary.csv",index=False);pd.DataFrame(details).to_csv(O/"inverse_paths.csv",index=False);pd.DataFrame(drows).to_csv(O/"inverse_date_spread.csv",index=False)
print(E.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print(X[(X.cost==.006)&(X.policy=="inverse")&(X.period=="all")][["schedule","scope","group","invested","mean","vs_whole","trim3","vs_same_m","vs_same_r","percentile","dd","complete_cap"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
gate={}
for (sched,scope,policy),T in X[(X.cost==.006)&X.period.isin(["early","late"])].groupby(["schedule","scope","policy"]):
 passed=[]
 for g,Q in T.groupby("group"):
  if ((Q.invested>=10)&(Q["mean"]>0)&(Q.trim3>0)&(Q.vs_same_m>0)&(Q.vs_same_r>0)&(Q["mean"]>Q.random)&(Q.dd>=Q.base_m_dd-1e-12)).all():passed.append(g)
 gate["/".join([sched,scope,policy])]=passed
(O/"inverse_result.json").write_text(json.dumps(dict(gates=gate,effects=len(E),paths=len(details)),indent=2),encoding="utf8");print(gate,flush=True)
