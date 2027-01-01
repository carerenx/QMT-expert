from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_regime_commonality_20270101";OLD=R/"dot_regime_style_20270101"
sys.path.insert(0,str(R/"lib"))
source=(OLD/"study.py").read_text(encoding="utf-8-sig").split("allrows=[];sentinel={}")[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_regime_commonality_20270101"')
source=source.replace('return dict(r10=r10[sched]','return dict(log_all=np.log(ratio),past_all=past,r20_all=r20,r10=r10[sched]')
exec(compile(source,"prior_adjusted_daily_features","exec"),globals())
groups=[];codes=[];xx=[];pp=[]
for g,path,n in folders:
 f=R/path;au=pd.read_csv(f/"audit.csv",dtype={"code":str});cs=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300");assert len(cs)==n and not set(cs)&set(codes)
 ac=actions(f)
 for k,c in enumerate(cs):
  x=read(c,f,ac);xx.append(x["log_all"]);pp.append(x["past_all"]);groups.append(g);codes.append(c)
  if (k+1)%60==0:print(g,k+1,flush=True)
 print(g,"loaded",len(cs),flush=True)
X=np.stack(xx,axis=1);P=np.stack(pp,axis=1);Y=EF["log_all"];del xx,pp
groups=np.asarray(groups);G=[x[0] for x in folders];assert X.shape==(1598,972) and len(set(codes))==972
T=len(days)
def prevsum(x,h):
 cs=np.concatenate([np.zeros((1,)+x.shape[1:]),np.cumsum(x,axis=0)],axis=0)
 out=np.full_like(x,np.nan,dtype=float);out[h:]=cs[h:T]-cs[:T-h];return out
def cov_stats(X,Y,h,forward=False):
 a=prevsum(X,h);b=prevsum(Y,h);xx=prevsum(X*X,h);yy=prevsum(Y*Y,h);xy=prevsum(X*Y[:,None],h)
 varX=xx/h-(a/h)**2;varY=yy/h-(b/h)**2;cov=xy/h-(a/h)*(b/h)[:,None]
 denom=varX*varY[:,None];r2=np.divide(cov**2,denom,out=np.full_like(cov,np.nan),where=denom>1e-18);beta=np.divide(cov,varY[:,None],out=np.full_like(cov,np.nan),where=varY[:,None]>1e-18)
 return np.clip(r2,0,1),beta
r2,beta=cov_stats(X,Y,60)
res=prevsum(X,20)-beta*prevsum(Y,20)[:,None]
r2f,bf=cov_stats(X,Y,10);fwdR=np.full_like(r2f,np.nan);fwdR[:T-11]=r2f[11:]
# At t: use t+1 through t+10 returns only as labels. Sum of those dates indexed t+11 in prevsum.
Fx=np.full_like(X,np.nan);Fy=np.full_like(Y,np.nan);Fx[:T-11]=prevsum(X,10)[11:];Fy[:T-11]=prevsum(Y,10)[11:]
# final t=T-11 (exit at last session), compute via cumulative inclusive endpoint.
Fx[T-11]=X[T-10:T].sum(axis=0);Fy[T-11]=Y[T-10:T].sum()
x=X[T-10:T];y=Y[T-10:T];xm=x-x.mean(axis=0);ym=y-y.mean();cv=(xm*ym[:,None]).sum(axis=0);den=(xm*xm).sum(axis=0)*(ym*ym).sum();fwdR[T-11]=np.divide(cv*cv,den,out=np.full(X.shape[1],np.nan),where=den>1e-18)
Fres=Fx-beta*Fy[:,None]
common=np.full((T,len(G)),np.nan);disp=np.full_like(common,np.nan);futureR=np.full_like(common,np.nan);futureD=np.full_like(common,np.nan);coverage=np.zeros_like(common,dtype=int)
for i,g in enumerate(G):
 ix=groups==g
 for t in range(60,T):
  z=ix&P[t]&np.isfinite(r2[t])&np.isfinite(res[t]);coverage[t,i]=z.sum()
  if z.sum()<5: continue
  common[t,i]=float(np.median(r2[t,z]));disp[t,i]=float(np.std(res[t,z],ddof=1))
  if t<=T-11:
   v=fwdR[t,z];v=v[np.isfinite(v)];w=Fres[t,z];w=w[np.isfinite(w)]
   if len(v)>=5:futureR[t,i]=np.median(v)
   if len(w)>=5:futureD[t,i]=np.std(w,ddof=1)
etf20=prevsum(Y,20);ev=[]
for gi,g in enumerate(G):
 c=np.delete(common,gi,axis=1);d=np.delete(disp,gi,axis=1)
 cavg=np.mean(c,axis=1);davg=np.mean(d,axis=1)
 cmed=pd.Series(cavg).rolling(120).median().shift(1).to_numpy();dmed=pd.Series(davg).rolling(120).median().shift(1).to_numpy()
 prev=""
 for t in range(start-1,T-10):
  assert np.isfinite([cavg[t],davg[t],cmed[t],dmed[t],etf20[t],futureR[t,gi],futureD[t,gi]]).all(),(g,t)
  hiC=cavg[t]>=cmed[t];hiD=davg[t]>=dmed[t]
  regime="systemic" if hiC else "structural" if hiD else "quiet"
  sub=("sys_up" if etf20[t]>0 else "sys_down") if hiC else regime
  age=age+1 if regime==prev else 1;prev=regime
  ev.append(dict(group=g,day=str(days[t].date()),end=str(days[t+10].date()),i=t,regime=regime,state=sub,age=age,common=float(cavg[t]),common_threshold=float(cmed[t]),resid=float(davg[t]),resid_threshold=float(dmed[t]),hi_common=bool(hiC),hi_disp=bool(hiD),etf20=float(etf20[t]),target_n=int(coverage[t,gi]),future_r2=float(futureR[t,gi]),future_disp=float(futureD[t,gi]),future_etf_vol=float(Y[t+1:t+11].std(ddof=1)),future_etf_log=float(Fy[t])))
S=pd.DataFrame(ev);S.to_csv(O/"daily_states.csv",index=False)
S=S[S.i>=start];assert len(S)==(T-10-start)*7
# Frozen previous exact 10-day candidates, same decision dates. 
C=pd.read_csv(R/"dot_regime_transition_20270101/daily_candidates.csv")
V=pd.read_csv(R/"dot_regime_transition_20270101/daily_states.csv")[["group","day","etf_fwd"]]
Q=S.merge(C,on=["group","day","end","i"],validate="one_to_many",suffixes=("","_prior")).merge(V,on=["group","day"],validate="many_to_one")
assert len(Q)==len(S)*2 and Q.set_index(["group","day","direction"]).index.is_unique
Q.to_csv(O/"state_candidates.csv",index=False)
audit=dict(stocks=len(codes),groups=len(G),daily_states=len(S),candidates=len(Q),first=str(days[start].date()),last=str(days[T-11].date()),valid_future=int(S.future_r2.notna().sum()),state_counts=S.state.value_counts().to_dict())
(O/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8");print(audit,flush=True)
