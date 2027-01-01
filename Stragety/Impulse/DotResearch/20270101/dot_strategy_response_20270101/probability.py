from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
R=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_strategy_response_20270101");O=R/"probability";O.mkdir(exist_ok=True)
P=pd.read_csv(R/"response_panel.csv");meta=json.loads((R/"audit.json").read_text());features=meta["features"];arms=meta["arms"];G=sorted(P.group.unique());days=sorted(P.day.unique());N=len(days);first=int(P.i.min())
X=np.stack([P[P.group==g].sort_values("i")[features].to_numpy() for g in G],axis=1);Y=np.stack([P[P.group==g].sort_values("i")[arms].to_numpy() for g in G],axis=1)
F0=np.stack([np.column_stack([np.ones(N),P[P.group==g].sort_values("i")[["sector_m_fraction","sector_r_fraction","stock_m_fraction","stock_r_fraction"]].to_numpy()]) for g in G],axis=1)
Alpha=Y-Y[:,:,0,None]*F0;binary=np.concatenate([(Y>0).astype(float),(Alpha[:,:,1:]>0).astype(float)],axis=2)
result=[];rows=[]
for k,g in enumerate(G):
 for scope in ["own","peer"]:
  yy=binary[:,k] if scope=="own" else np.delete(binary,k,axis=1).mean(axis=1)
  for j in range(370,N):
   if (j%10) not in (0,5):continue
   tr=np.arange(max(0,j-610),j-10);assert len(tr)>=360 and tr[-1]+10<j
   xx=X[tr,k];mean=xx.mean(0);sd=np.where(xx.std(0)>1e-12,xx.std(0),1);Z=np.column_stack([np.ones(len(xx)),np.clip((xx-mean)/sd,-3,3)])
   pen=np.diag([0]+[10.]*len(features));B=np.linalg.solve(Z.T@Z*.1+pen,Z.T@yy[tr]*.1);p=np.clip(np.r_[1,np.clip((X[j,k]-mean)/sd,-3,3)]@B,0,1);b=yy[tr].mean(0);y=binary[j,k]
   for lab in range(9):
    rows.append(dict(group=g,scope=scope,clock="base" if j%10==0 else "shift5",day=days[j],end=(P[P.group==g].sort_values("i").end.iloc[j]),label=("net_"+arms[lab] if lab<5 else "alpha_"+arms[lab-4]),actual=y[lab],prob=p[lab],base=b[lab],brier_gain=(y[lab]-b[lab])**2-(y[lab]-p[lab])**2,correct=(p[lab]>.5)==bool(y[lab]),base_correct=(b[lab]>.5)==bool(y[lab])))
   for policy,score in [("win_net",p[:5]),("win_joint",np.r_[p[0],np.minimum(p[1:5],p[5:])]),("base_win_net",b[:5]),("base_win_joint",np.r_[b[0],np.minimum(b[1:5],b[5:])])]:
    k1=int(np.argmax(score));on=score[k1]>.5;result.append(dict(group=g,scope=scope,clock="base" if j%10==0 else "shift5",day=days[j],i=j,policy=policy,action=arms[k1] if on else "cash",net=Y[j,k,k1] if on else 0.,frac=F0[j,k,k1] if on else 0.,etf=Y[j,k,0]*F0[j,k,k1] if on else 0.))
R0=pd.DataFrame(rows);R0.to_csv(O/"labels.csv",index=False);Q=pd.DataFrame(result);dates=P[P.group==G[0]].sort_values("i")[["day","end"]];Q=Q.merge(dates,on="day",validate="many_to_one");Q.to_csv(O/"paths.csv",index=False)
effect=[];summary=[]
for (scope,clock),W in R0.groupby(["scope","clock"]):
 for per,T in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  for typ,U in [("all",T),("net",T[T.label.str.startswith("net")]),("alpha",T[T.label.str.startswith("alpha")])]:
   A=U.groupby("day").brier_gain.mean().to_numpy();n=len(A);rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"prob/{scope}/{clock}/{per}/{typ}".encode()).digest()[:8],"little"));idx=((rng.integers(0,n,size=(10000,(n+3)//4))[:,:,None]+np.arange(4))%n).reshape(10000,-1)[:,:n]
   ci=np.quantile(A[idx].mean(1),[.025,.975]);effect.append(dict(scope=scope,clock=clock,period=per,typ=typ,n=n,gain=A.mean(),lo=ci[0],hi=ci[1],accuracy=U.correct.mean(),base_accuracy=U.base_correct.mean()))
for (g,scope,clock,policy),W in Q.groupby(["group","scope","clock","policy"]):
 B=Q[(Q.group==g)&(Q.scope==scope)&(Q.clock==clock)&(Q.policy==("base_win_net" if policy in ("win_net","base_win_net") else "base_win_joint"))].set_index("day")
 for per,T in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  T=T.sort_values("i");n=len(T);net=T.net.to_numpy();d=net-T.etf.to_numpy();base=B.loc[T.day].net.to_numpy();dd=net-base
  eq=np.r_[1,np.cumprod(1+net)];summary.append(dict(group=g,scope=scope,clock=clock,policy=policy,period=per,n=n,invested=(T.frac>0).sum(),net=net.mean(),ETF_excess=d.mean(),trim3_ETF=np.sort(d)[:-3].mean(),vs_probbase=dd.mean(),trim3_probbase=np.sort(dd)[:-3].mean(),DD=(eq/np.maximum.accumulate(eq)-1).min()))
E=pd.DataFrame(effect);E.to_csv(O/"brier_effect.csv",index=False);S=pd.DataFrame(summary);S.to_csv(O/"summary.csv",index=False)
A=S.groupby(["scope","clock","period","policy"],as_index=False).agg(net=("net","mean"),ETF_excess=("ETF_excess","mean"),trim3_ETF=("trim3_ETF","mean"),vs_probbase=("vs_probbase","mean"),trim3_probbase=("trim3_probbase","mean"),dd=("DD","mean"));A.to_csv(O/"aggregate.csv",index=False)
print(E[E.period.eq("late")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print(A[(A.period=="late")&A.policy.isin(["win_net","win_joint"])].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
