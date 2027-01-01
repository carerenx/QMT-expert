from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_strategy_response_20270101")
P=pd.read_csv(O/"response_panel.csv");meta=json.loads((O/"audit.json").read_text())
features=meta["features"];arms=meta["arms"];assert len(features)==8 and arms==["ETF","sector_m","sector_r","stock_m","stock_r"]
G=sorted(P.group.unique());days=sorted(P.day.unique());first=int(P.i.min());L=len(days);assert L==1343 and len(G)==7
I=P[P.group==G[0]].sort_values("i").i.to_numpy();assert np.array_equal(I,np.arange(first,first+L))
X=np.stack([P[P.group==g].sort_values("i")[features].to_numpy() for g in G],axis=1);Y=np.stack([P[P.group==g].sort_values("i")[arms].to_numpy() for g in G],axis=1)
assert np.isfinite(X).all() and np.isfinite(Y).all()
trainbase=np.arange(0,L,10);pred=[];fits=[]
for k,g in enumerate(G):
 for scope in ["peer","own"]:
  if scope=="peer":
   y=np.delete(Y,k,axis=1).mean(axis=1);down=np.maximum(-np.delete(Y,k,axis=1),0).mean(axis=1)
  else:y=Y[:,k];down=np.maximum(-y,0)
  cache=None;prev=None
  for j in range(L):
   eligible=trainbase[trainbase+10<j][-60:]
   if len(eligible)<36:continue
   feat=X[j,k]
   signature=(int(eligible[0]),int(eligible[-1]))
   if signature!=prev:
    xx=X[eligible,k];yy=np.concatenate([y[eligible],down[eligible]],axis=1);mean=xx.mean(0);sd=xx.std(0);sd=np.where(sd>1e-12,sd,1)
    z=np.clip((xx-mean)/sd,-3,3);Z=np.column_stack([np.ones(len(xx)),z]);pen=np.diag([0]+[10.]*len(features))
    B=np.linalg.solve(Z.T@Z+pen,Z.T@yy);inter=yy.mean(0)
    cache=(mean,sd,B,inter);prev=signature
    fits.append(dict(group=g,scope=scope,fit_day=days[j],first_train=days[eligible[0]],last_train=days[eligible[-1]],last_matured=days[eligible[-1]+10],n=len(eligible)))
   mean,sd,B,inter=cache;test=np.r_[1,np.clip((feat-mean)/sd,-3,3)];v=test@B;mu=v[:5];risk=np.maximum(v[5:],0);imu=inter[:5];irisk=inter[5:]
   row=dict(group=g,scope=scope,day=days[j],i=int(I[j]),n=len(eligible),train_first=days[eligible[0]],train_last=days[eligible[-1]],last_matured=days[eligible[-1]+10])
   assert row["last_matured"]<row["day"]
   for z,a in enumerate(arms):row.update({a+"_mu":mu[z],a+"_risk":risk[z],a+"_imu":imu[z],a+"_irisk":irisk[z]})
   for name,scores in [("ridge_mean",mu),("ridge_risk",mu-.25*risk),("mean_only",imu),("risk_only",imu-.25*irisk)]:
    ix=int(np.argmax(scores));row[name]=arms[ix] if scores[ix]>0 else "cash";row[name+"_score"]=float(max(scores[ix],0))
   pred.append(row)
 print(g,"forecast dates",sum(x["group"]==g for x in pred),flush=True)
F=pd.DataFrame(pred);F.to_csv(O/"forecasts.csv",index=False);pd.DataFrame(fits).to_csv(O/"fits.csv",index=False)
assert (F.last_matured<F.day).all()
R=F.merge(P,on=["group","day","i"],validate="many_to_one")
R["period"]=np.where(R.day<"2024-01-01","early","late")
# Forecast diagnostic fixed blocks, target returns only. Never use actual target label for training peer model.
diag=[];diagrows=[];paths=[];daily=[];schedules=[]
policies=["ridge_mean","ridge_risk","mean_only","risk_only"]+arms+["cash"]
def action_value(Q,action):
 n=len(Q);net=np.zeros(n);frac=np.zeros(n);cap=np.zeros(n,int);seat=np.zeros(n,int)
 for a in arms:
  ix=action==a
  net[ix]=Q[a].to_numpy()[ix]
  if a=="ETF":frac[ix]=1
  else:
   frac[ix]=Q[a+"_fraction"].to_numpy()[ix]
   cap[ix]=Q[a+"_cap"].to_numpy()[ix];seat[ix]=Q[a+"_selected"].to_numpy()[ix]
 return net,frac,cap,seat
for (g,scope),W in R.groupby(["group","scope"]):
 W=W.sort_values("i")
 for clock,offset in [("base",0),("shift5",5)]:
  T=W[(W.i-first)%10==offset].copy();assert (T.i.diff().dropna()>=10).all()
  y=T[arms].to_numpy();mu=T[[a+"_mu" for a in arms]].to_numpy();imu=T[[a+"_imu" for a in arms]].to_numpy()
  risk=T[[a+"_risk" for a in arms]].to_numpy();irisk=T[[a+"_irisk" for a in arms]].to_numpy();d=np.maximum(-y,0)
  for j,x in enumerate(T.itertuples()):
   for k,a in enumerate(arms):
    diagrows.append(dict(group=g,scope=scope,clock=clock,day=x.day,end=x.end,arm=a,actual=y[j,k],mu=mu[j,k],intercept=imu[j,k],risk=risk[j,k],intercept_risk=irisk[j,k],mse_gain=(y[j,k]-imu[j,k])**2-(y[j,k]-mu[j,k])**2,down_mse_gain=(d[j,k]-irisk[j,k])**2-(d[j,k]-risk[j,k])**2))
  for name in policies:
   action=T[name].to_numpy() if name in ["ridge_mean","ridge_risk","mean_only","risk_only"] else np.full(len(T),name)
   net,frac,cap,seat=action_value(T,action)
   int_name="mean_only" if name=="ridge_mean" else "risk_only"
   ia=T[int_name].to_numpy();ival,ifrac,ic,iss=action_value(T,ia)
   # Same-date, fraction-matched intercept portfolio return: normalize actual candidate fraction where possible.
   intmatch=np.divide(ival,ifrac,out=np.zeros_like(ival),where=ifrac>0)*frac
   for j,x in enumerate(T.itertuples()):
    paths.append(dict(group=g,scope=scope,clock=clock,day=x.day,end=x.end,i=x.i,policy=name,action=action[j],net=net[j],frac=frac[j],cap=cap[j],seats=seat[j],ETF=x.ETF*frac[j],intercept=ival[j],intercept_matched=intmatch[j],intercept_action=ia[j],train_last=x.train_last,last_matured=x.last_matured))
  schedules.append(dict(group=g,scope=scope,clock=clock,n=len(T),first=T.day.iloc[0],last=T.day.iloc[-1]))
 # Separate continuously admitted events per policy; no policy gets extra events while invested.
 for name in ["ridge_mean","ridge_risk","mean_only","risk_only"]:
  free=-1;sel=[]
  for x in W.itertuples():
   act=getattr(x,name)
   if x.i>=free and act!="cash":sel.append(x.i);free=x.i+10
  T=W[W.i.isin(sel)].copy();assert (T.i.diff().dropna()>=10).all()
  if len(T)==0:continue
  ac=T[name].to_numpy();net,frac,cap,seat=action_value(T,ac);ia=T["mean_only" if name=="ridge_mean" else "risk_only"].to_numpy();ival,ifrac,_,_=action_value(T,ia)
  for j,x in enumerate(T.itertuples()):
   daily.append(dict(group=g,scope=scope,clock="admitted",day=x.day,end=x.end,i=x.i,policy=name,action=ac[j],net=net[j],frac=frac[j],cap=cap[j],seats=seat[j],ETF=x.ETF*frac[j],intercept=ival[j],intercept_action=ia[j]))
Paths=pd.DataFrame(paths);Paths.to_csv(O/"policy_paths.csv",index=False);D=pd.DataFrame(daily);D.to_csv(O/"admitted_paths.csv",index=False);A=pd.DataFrame(diagrows);A.to_csv(O/"forecast_labels.csv",index=False);pd.DataFrame(schedules).to_csv(O/"schedules.csv",index=False)
# Forecast performance per arm, no looking at actual outcomes for action selection.
for (g,scope,clock,arm),W in A.groupby(["group","scope","clock","arm"]):
 for per,Q in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  a=Q.actual.to_numpy();v=Q.mu.to_numpy();b=Q.intercept.to_numpy();ds=np.maximum(-a,0)
  diag.append(dict(group=g,scope=scope,clock=clock,arm=arm,period=per,n=len(Q),rmse=float(np.sqrt(((a-v)**2).mean())),base_rmse=float(np.sqrt(((a-b)**2).mean())),mse_gain=((a-b)**2-(a-v)**2).mean(),down_mse_gain=Q.down_mse_gain.mean(),corr=pd.Series(a).corr(pd.Series(v)),sign_match=((a>0)==(v>0)).mean()))
Z=pd.DataFrame(diag);Z.to_csv(O/"forecast_summary.csv",index=False)
# date/arm/group comparisons, correlated dates clustered; group average and ETF not artificially independent.
effect=[]
for (scope,clock),W in A.groupby(["scope","clock"]):
 for per,Q in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  for arm in ["ALL"]+arms:
   T=Q if arm=="ALL" else Q[Q.arm==arm]
   U=T.groupby("day",sort=True)[["mse_gain","down_mse_gain"]].mean();n=len(U);rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"mse/{scope}/{clock}/{per}/{arm}".encode()).digest()[:8],"little"))
   ids=((rng.integers(0,n,size=(10000,(n+3)//4))[:,:,None]+np.arange(4))%n).reshape(10000,-1)[:,:n]
   for metric in ["mse_gain","down_mse_gain"]:
    v=U[metric].to_numpy();ci=np.quantile(v[ids].mean(axis=1),[.025,.975]);effect.append(dict(scope=scope,clock=clock,period=per,arm=arm,metric=metric,n=n,gain=v.mean(),ci_low=ci[0],ci_high=ci[1]))
pd.DataFrame(effect).to_csv(O/"forecast_effect.csv",index=False)
# Portfolio summary of common fixed windows and separate admitted schedules.
out=[]
for (g,scope,clock,policy),W in pd.concat([Paths,D],ignore_index=True).groupby(["group","scope","clock","policy"]):
 for per,Q in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  Q=Q.sort_values("i");n=len(Q)
  if not n:continue
  a=Q.net.to_numpy();f=Q.frac.to_numpy();act=Q.action.to_numpy();et=Q.ETF.to_numpy();ic=Q.intercept.to_numpy();diff=a-ic;edf=a-et;eq=np.r_[1,np.cumprod(1+a)];base=np.r_[1,np.cumprod(1+et)]
  random=np.nan;pct=np.nan
  if clock!="admitted":
   T=P[P.group.eq(g)].set_index("day").loc[Q.day]
   labels=np.zeros((n,6))
   for k,arm in enumerate(arms):
    if arm=="ETF":labels[:,k]=T[arm]
    else:
     frac=T[arm+"_fraction"].to_numpy();labels[:,k]=np.divide(T[arm],frac,out=np.zeros(n),where=frac>0)
   action_index=np.array([arms.index(x) if x in arms else 5 for x in act]);yr=Q.day.str[:4].to_numpy();rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"policy/{g}/{scope}/{clock}/{policy}/{per}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
   for y0 in np.unique(yr):
    ix=np.flatnonzero(yr==y0);z=rng.random((5000,len(ix))).argsort(axis=1)
    aa=action_index[ix][z];ff=f[ix][z];dr+=(labels[ix[None,:],aa]*ff).sum(axis=1)/n
   random=dr.mean();pct=(dr<a.mean()-1e-12).mean()+.5*(abs(dr-a.mean())<=1e-12).mean()
  trim=lambda v:float(np.sort(v)[:-3].mean()) if len(v)>3 else np.nan
  count=int((f>0).sum());seat=int(Q.seats.sum())
  out.append(dict(group=g,scope=scope,clock=clock,policy=policy,period=per,n=n,positive_positions=count,frac=f.mean(),net=a.mean(),net_invested=a[f>0].mean() if count else None,ETF_excess=edf.mean(),trim3_ETF=trim(edf),intercept_diff=diff.mean(),trim3_intercept=trim(diff),trim3_net=trim(a),dd=(eq/np.maximum.accumulate(eq)-1).min(),matched_etf_dd=(base/np.maximum.accumulate(base)-1).min(),compound=eq[-1]-1,random=random,pct=pct,seats=seat,cap=Q.cap.sum()/seat if seat else None))
U=pd.DataFrame(out);U.to_csv(O/"policy_summary.csv",index=False)
AG=U.groupby(["scope","clock","period","policy"],as_index=False).agg(n=("n","mean"),invested=("positive_positions","mean"),net=("net","mean"),ETF_excess=("ETF_excess","mean"),trim3_ETF=("trim3_ETF","mean"),intercept_diff=("intercept_diff","mean"),trim3_intercept=("trim3_intercept","mean"),positive=("net",lambda z:int((z>0).sum())),frac=("frac","mean"),pct=("pct","mean"),cap=("cap","mean"),dd=("dd","mean"))
AG.to_csv(O/"aggregate.csv",index=False)
gate={}
for (scope,policy),W in U[U.policy.isin(["ridge_mean","ridge_risk"])&U.clock.isin(["base","shift5"])&U.period.isin(["early","late"])].groupby(["scope","policy"]):
 passed=[]
 for g,Q in W.groupby("group"):
  if len(Q)==4 and ((Q.positive_positions>=10)&(Q.net>0)&(Q.trim3_ETF>0)&(Q.trim3_intercept>0)&(Q.net>Q.random)&((Q.seats==0)|(Q.cap>=.8))).all():passed.append(g)
 gate[scope+"/"+policy]=dict(groups=passed,pass_gate=len(passed)>=5)
result=dict(forecast_rows=len(F),fits=len(fits),fixed_policy_paths=len(Paths),admitted_paths=len(D),forecast_label_paths=len(A),first_eval=F.day.min(),last_eval=F.day.max(),gate=gate)
(O/"result.json").write_text(json.dumps(result,indent=2),encoding="utf8");print(result,flush=True)
EF=pd.DataFrame(effect);print("FORECAST recent and early ALL MSE gain",EF[(EF.arm=="ALL")&(EF.metric=="mse_gain")].to_string(index=False,float_format=lambda x:f"{10000*x:.3f}"),flush=True)
print("RECENT allocation (pct units)",AG[(AG.period=="late")&AG.policy.isin(["ridge_mean","ridge_risk","mean_only","risk_only","ETF"])].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
