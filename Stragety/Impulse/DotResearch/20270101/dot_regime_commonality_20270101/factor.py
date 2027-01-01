from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_commonality_20270101")
s=(O/"daily.py").read_text(encoding="utf-8-sig").split("r2,beta=cov_stats")[0]
exec(compile(s,"same_adjusted_day_data","exec"),globals())
# factor availability must precede all state estimators; only observations having sufficient previous liquidity
gr=np.full((T,len(G)),np.nan)
for gi,g in enumerate(G):
 z=groups==g
 for t in range(T):
  ok=z&P[t]
  if ok.sum()>=5:gr[t,gi]=X[t,ok].mean()
valid=np.isfinite(gr).all(axis=1);first=int(np.flatnonzero(valid)[0]);assert valid[first:].all() and first+60+120<start
# pre-warmup zero fill only; require full 60+120 prior actual observations in every state decision
gr[:first]=0
ev={"equal_factor":[],"group_sync":[]};matched=[]
Base=pd.read_csv(O/"daily_states.csv");Base=Base[Base.i>=start].set_index(["group","i"])
for gi,g in enumerate(G):
 other=groups!=g;gg=np.delete(gr,gi,axis=1);Y2=gg.mean(axis=1)
 r2,beta=cov_stats(X,Y2,60);res=prevsum(X,20)-beta*prevsum(Y2,20)[:,None]
 cm=np.full((T,len(G)),np.nan);ds=np.full_like(cm,np.nan);target_future=np.full(T,np.nan);target_disp=np.full(T,np.nan)
 # future realized covariance against the same other-group factor
 r2f,bf=cov_stats(X,Y2,10);F=np.full_like(r2f,np.nan);F[:T-11]=r2f[11:]
 xx0=X[T-10:T];yy0=Y2[T-10:T];xx0=xx0-xx0.mean(0);yy0=yy0-yy0.mean();den=(xx0*xx0).sum(0)*(yy0*yy0).sum();cv=(xx0*yy0[:,None]).sum(0);F[T-11]=np.divide(cv*cv,den,out=np.full(X.shape[1],np.nan),where=den>1e-18)
 Fx=np.full_like(X,np.nan);Fy=np.full(T,np.nan);Fx[:T-11]=prevsum(X,10)[11:];Fy[:T-11]=prevsum(Y2,10)[11:];Fx[T-11]=X[T-10:T].sum(0);Fy[T-11]=Y2[T-10:T].sum()
 fres=Fx-beta*Fy[:,None]
 for t in range(first+60,T):
  for k,h in enumerate(G):
   z=(groups==h)&P[t]&np.isfinite(r2[t])&np.isfinite(res[t])
   if z.sum()<5:continue
   cm[t,k]=np.median(r2[t,z]);ds[t,k]=np.std(res[t,z],ddof=1)
   if k==gi and t<=T-11:
    f=F[t,z];d=fres[t,z];f=f[np.isfinite(f)];d=d[np.isfinite(d)]
    if len(f)>=5:target_future[t]=np.median(f);target_disp[t]=np.std(d,ddof=1)
 avg=np.mean(np.delete(cm,gi,axis=1),axis=1);disp=np.mean(np.delete(ds,gi,axis=1),axis=1)
 # independent group-level correlation, six time series only, previous 60 daily returns
 sync=np.full(T,np.nan)
 for t in range(first+60,T):
  mat=np.corrcoef(gg[t-60:t],rowvar=False);sync[t]=float(mat[np.triu_indices(6,1)].mean())
 for name,com in [("equal_factor",avg),("group_sync",sync)]:
  cm0=pd.Series(com).rolling(120).median().shift(1).to_numpy();ds0=pd.Series(disp).rolling(120).median().shift(1).to_numpy();prev="";age=0
  for t in range(start,T-10):
   old=Base.loc[(g,t)]
   assert np.isfinite([com[t],disp[t],cm0[t],ds0[t],target_future[t],target_disp[t]]).all()
   hc=com[t]>=cm0[t];hd=disp[t]>=ds0[t];reg="systemic" if hc else "structural" if hd else "quiet";st=("sys_up" if old.etf20>0 else "sys_down") if hc else reg
   age=age+1 if reg==prev else 1;prev=reg
   row=dict(group=g,day=old.day,end=old.end,i=t,regime=reg,state=st,age=age,common=float(com[t]),common_threshold=float(cm0[t]),resid=float(disp[t]),resid_threshold=float(ds0[t]),hi_common=bool(hc),hi_disp=bool(hd),etf20=float(old.etf20),target_n=int(old.target_n),future_r2=float(target_future[t]),future_disp=float(target_disp[t]),future_etf_vol=float(old.future_etf_vol),future_etf_log=float(old.future_etf_log),future_etf_r2=float(old.future_r2),future_etf_disp=float(old.future_disp),old_regime=old.regime,old_state=old.state,ew_recent20=float(Y2[t-20:t].sum()))
   ev[name].append(row)
 print(g,"target excluded alternatives",flush=True)
C=pd.read_csv(R/"dot_regime_transition_20270101/daily_candidates.csv")
V=pd.read_csv(R/"dot_regime_transition_20270101/daily_states.csv")[["group","day","etf_fwd"]]
for name,rows in ev.items():
 F=O/name;F.mkdir(exist_ok=True);S=pd.DataFrame(rows);assert len(S)==9401
 S.to_csv(F/"daily_states.csv",index=False);Q=S.merge(C,on=["group","day","end","i"],validate="one_to_many",suffixes=("","_prior")).merge(V,on=["group","day"],validate="many_to_one");assert len(Q)==18802;Q.to_csv(F/"state_candidates.csv",index=False)
 audit=dict(stocks=972,groups=7,daily_states=len(S),candidates=len(Q),first=str(days[start].date()),last=str(days[T-11].date()),factor_first=str(days[first].date()),state_counts=S.state.value_counts().to_dict())
 (F/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8");print(name,audit,flush=True)
