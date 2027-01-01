from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_strategy_response_20270101");O=ROOT/"daily_train";O.mkdir(exist_ok=True)
P=pd.read_csv(ROOT/"response_panel.csv");meta=json.loads((ROOT/"audit.json").read_text());features=meta["features"];arms=meta["arms"]
G=sorted(P.group.unique());days=sorted(P.day.unique());first=int(P.i.min());L=len(days);I=P[P.group==G[0]].sort_values("i").i.to_numpy()
assert L==1343 and np.array_equal(I,np.arange(first,first+L))
X=np.stack([P[P.group==g].sort_values("i")[features].to_numpy() for g in G],axis=1);Y=np.stack([P[P.group==g].sort_values("i")[arms].to_numpy() for g in G],axis=1)
fracnames=["sector_m_fraction","sector_r_fraction","stock_m_fraction","stock_r_fraction"]
F0=np.stack([np.column_stack([np.ones(L),P[P.group==g].sort_values("i")[fracnames].to_numpy()]) for g in G],axis=1)
Alpha=Y-Y[:,:,0,None]*F0;assert np.abs(Alpha[:,:,0]).max()<1e-12
trainbase=np.arange(L);pred=[];fits=[]
for k,g in enumerate(G):
 for scope in ["peer","own"]:
  if scope=="peer":
   yy=np.delete(Y,k,axis=1);y=yy.mean(axis=1);down=np.maximum(-yy,0).mean(axis=1);al=np.delete(Alpha,k,axis=1).mean(axis=1);fr=np.delete(F0,k,axis=1).mean(axis=1)
  else:y=Y[:,k];down=np.maximum(-y,0);al=Alpha[:,k];fr=F0[:,k]
  for j in range(L):
   eligible=trainbase[trainbase+10<j][-600:]
   if len(eligible)<360:continue
   xx=X[eligible,k];yy=np.concatenate([y[eligible],down[eligible],al[eligible],fr[eligible]],axis=1)
   mean=xx.mean(0);sd=xx.std(0);sd=np.where(sd>1e-12,sd,1);z=np.clip((xx-mean)/sd,-3,3);Z=np.column_stack([np.ones(len(xx)),z]);pen=np.diag([0]+[10.]*len(features))
   B=np.linalg.solve((Z.T@Z)*.1+pen,(Z.T@yy)*.1);inter=yy.mean(0)
   test=np.r_[1,np.clip((X[j,k]-mean)/sd,-3,3)];v=test@B;mu=v[:5];risk=np.maximum(v[5:10],0);amu=v[10:15];fp=np.clip(v[15:20],0,1);decomp=mu[0]*fp+amu;assert abs(decomp[0]-mu[0])<1e-10
   imu=inter[:5];irisk=inter[5:10]
   row=dict(group=g,scope=scope,day=days[j],i=int(I[j]),n=len(eligible),train_first=days[eligible[0]],train_last=days[eligible[-1]],last_matured=days[eligible[-1]+10])
   assert row["last_matured"]<row["day"]
   for q,a in enumerate(arms):row.update({a+"_mu":mu[q],a+"_risk":risk[q],a+"_imu":imu[q],a+"_irisk":irisk[q],a+"_alpha":amu[q],a+"_ialpha":inter[10+q],a+"_forecast_fraction":fp[q],a+"_decomp_mu":decomp[q]})
   for name,scores in [("ridge_mean",mu),("ridge_risk",mu-.25*risk),("decomp_mean",decomp),("decomp_risk",decomp-.25*risk),("mean_only",imu),("risk_only",imu-.25*irisk)]:
    i=int(np.argmax(scores));row[name]=arms[i] if scores[i]>0 else "cash";row[name+"_score"]=float(max(scores[i],0))
   pred.append(row);fits.append(dict(group=g,scope=scope,fit_day=days[j],first_train=days[eligible[0]],last_train=days[eligible[-1]],last_matured=days[eligible[-1]+10],n=len(eligible),effective_n=len(eligible)/10))
 print(g,"dense forecasts",flush=True)
F=pd.DataFrame(pred);F.to_csv(O/"forecasts.csv",index=False);pd.DataFrame(fits).to_csv(O/"fits.csv",index=False)
assert (F.last_matured<F.day).all()
# Retain exact previous evaluation code and extend with the two prefrozen decomposition policies.
s=(ROOT/"model.py").read_text(encoding="utf-8-sig");s="R=F.merge"+s.split("R=F.merge",1)[1]
s=s.replace('["ridge_mean","ridge_risk","mean_only","risk_only"]','["ridge_mean","ridge_risk","decomp_mean","decomp_risk","mean_only","risk_only"]')
s=s.replace('if name=="ridge_mean" else "risk_only"','if name in ("ridge_mean","decomp_mean") else "risk_only"')
s=s.replace('U.policy.isin(["ridge_mean","ridge_risk"])','U.policy.isin(["ridge_mean","ridge_risk","decomp_mean","decomp_risk"])')
s=s.replace('["ridge_mean","ridge_risk","mean_only","risk_only","ETF"]','["ridge_mean","ridge_risk","decomp_mean","decomp_risk","mean_only","risk_only","ETF"]')
exec(compile(s,"same_frozen_evaluation","exec"),globals())
# Compare MSE on same fixed dates including the decomposition, and alpha forecasts separately.
M=F.merge(P,on=["group","day","i"],validate="many_to_one");out=[];labels=[]
for (g,scope),W in M.groupby(["group","scope"]):
 for clock,offset in [("base",0),("shift5",5)]:
  T=W[(W.i-first)%10==offset].sort_values("i")
  for arm in arms:
   y=T[arm].to_numpy();d=T[arm+"_decomp_mu"].to_numpy();b=T[arm+"_imu"].to_numpy();v=T[arm+"_mu"].to_numpy()
   fr=np.ones(len(T)) if arm=="ETF" else T[arm+"_fraction"].to_numpy();a=y-T.ETF.to_numpy()*fr
   aa=T[arm+"_alpha"].to_numpy();ab=T[arm+"_ialpha"].to_numpy()
   for j,x in enumerate(T.itertuples()):
    labels.append(dict(group=g,scope=scope,clock=clock,day=x.day,end=x.end,arm=arm,direct_gain=(y[j]-b[j])**2-(y[j]-v[j])**2,decomp_gain=(y[j]-b[j])**2-(y[j]-d[j])**2,alpha_gain=(a[j]-ab[j])**2-(a[j]-aa[j])**2))
T=pd.DataFrame(labels);T.to_csv(O/"decomp_labels.csv",index=False)
for (scope,clock),W in T.groupby(["scope","clock"]):
 for per,Q in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  for arm in ["ALL"]+arms:
   q=Q if arm=="ALL" else Q[Q.arm==arm];d=q.groupby("day")[["direct_gain","decomp_gain","alpha_gain"]].mean();n=len(d);rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"dense/{scope}/{clock}/{per}/{arm}".encode()).digest()[:8],"little"));ix=((rng.integers(0,n,size=(10000,(n+3)//4))[:,:,None]+np.arange(4))%n).reshape(10000,-1)[:,:n]
   for metric in d:
    v=d[metric].to_numpy();ci=np.quantile(v[ix].mean(1),[.025,.975]);out.append(dict(scope=scope,clock=clock,period=per,arm=arm,metric=metric,n=n,gain=v.mean(),lo=ci[0],hi=ci[1]))
E=pd.DataFrame(out);E.to_csv(O/"decomp_effect.csv",index=False);print("DENSE DIRECT/DECOMP recent ALL",E[(E.period=="late")&(E.arm=="ALL")].to_string(index=False,float_format=lambda x:f"{10000*x:.3f}"),flush=True)
