from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_style_20270101");rows=[];paths=[];bull=[]
for name,folder in [("base",O),("shift5",O/"shift5")]:
 A=pd.read_csv(folder/"factor_paths.csv");S=pd.read_csv(folder/"states.csv");A=A.merge(S[["j","market","payoff"]],on="j",validate="many_to_one");A=A[A.payoff!="W"].copy();A["period"]=np.where(A.start<"2024-01-01","early","late")
 V=A.pivot(index="j",columns="group",values="corr");assert V.shape[1]==7 and V.notna().all().all()
 for g,Q in A.groupby("group"):
  others=V.drop(columns=[g]);assert others.shape[1]==6
  votes=(others>0).sum(axis=1);neg=(others<0).sum(axis=1);state=pd.Series(np.where(votes>=4,"M",np.where(neg>=4,"R","C")),index=others.index)
  Q=Q.copy();Q["state"]=Q.j.map(state);Q["votes"]=Q.j.map(votes);Q["neg_votes"]=Q.j.map(neg);Q["choice"]=np.where(Q.state=="M","R",np.where(Q.state=="R","M","C"))
  for x in Q.itertuples():paths.append(dict(schedule=name,group=g,j=x.j,start=x.start,end=x.end,state=x.state,votes=x.votes,neg_votes=x.neg_votes,choice=x.choice,momentum=x.momentum-.006,reversal=x.reversal-.006,whole=x.whole-.006,cap=x.mom_cap if x.choice=="M" else x.rev_cap if x.choice=="R" else 0))
  for p,T in [("all",Q),("early",Q[Q.period=="early"]),("late",Q[Q.period=="late"])]:
   T=T.sort_values("j");n=len(T);m=T.momentum.to_numpy()-.006;r=T.reversal.to_numpy()-.006;w=T.whole.to_numpy()-.006
   ch=T.choice.to_numpy();on=ch!="C";act=np.where(ch=="M",m,np.where(ch=="R",r,0));d=act-w*on
   year=T.start.str[:4].to_numpy();rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"consensus/{name}/{g}/{p}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
   for y in np.unique(year):
    ix=np.flatnonzero(year==y);z=rng.random((5000,len(ix))).argsort(axis=1);a=ch[ix][z];dr+=np.where(a=="M",m[ix][None,:],np.where(a=="R",r[ix][None,:],0)).sum(axis=1)/n
   eq=np.r_[1,np.cumprod(1+act)];bm=np.r_[1,np.cumprod(1+m)];cap=np.where(ch=="M",T.mom_cap,np.where(ch=="R",T.rev_cap,0))
   sp=m-r;pos=T.state.to_numpy()=="M";neg=T.state.to_numpy()=="R"
   rows.append(dict(schedule=name,group=g,period=p,n=n,invested=int(on.sum()),persist=int(pos.sum()),rotate=int(neg.sum()),spread_persist=sp[pos].mean() if pos.any() else None,spread_rotate=sp[neg].mean() if neg.any() else None,contrast=sp[neg].mean()-sp[pos].mean() if pos.any() and neg.any() else None,net=act.mean(),vs_whole=d.mean(),trim3=np.sort(d)[:-3].mean(),same_m=(act-m*on).mean(),same_r=(act-r*on).mean(),rnd=dr.mean(),percentile=(dr<act.mean()-1e-12).mean()+.5*(abs(dr-act.mean())<=1e-12).mean(),dd=(eq/np.maximum.accumulate(eq)-1).min(),base_m_dd=(bm/np.maximum.accumulate(bm)-1).min(),complete_cap=int(((cap==5)&on).sum())))
   L=T[T.market=="bull"];v=L.momentum-.006;a=L.momentum-L.whole
   if len(L)>3:bull.append(dict(schedule=name,group=g,period=p,n=len(L),net=v.mean(),trim3_net=np.sort(v)[:-3].mean(),alpha=a.mean(),trim3_alpha=np.sort(a)[:-3].mean(),full_cap=int((L.mom_cap==5).sum())))
X=pd.DataFrame(rows);X.to_csv(O/"consensus_summary.csv",index=False);pd.DataFrame(paths).to_csv(O/"consensus_paths.csv",index=False);pd.DataFrame(bull).to_csv(O/"bull_robustness.csv",index=False)
print(X[X.period=="all"][["schedule","group","invested","spread_persist","spread_rotate","contrast","net","trim3","same_m","same_r","percentile","complete_cap"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print("\nLatetime contrasts",X[X.period=="late"].pivot(index="group",columns="schedule",values=["contrast","net","trim3"]).mul(100).round(3).to_string())
