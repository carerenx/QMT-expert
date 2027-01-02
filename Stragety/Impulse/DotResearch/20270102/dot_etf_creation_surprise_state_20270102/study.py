from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,itertools
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
R=Path.cwd();O=R/'research/dot_etf_creation_surprise_state_20270102';O.mkdir(parents=True,exist_ok=True);SS=R/'research/dot_sse_etf_size_history_alt_20270102';SZ=R/'research/dot_szse_etf_share_history_20270102'
protocol=dict(scope='New economic test of unexpected ETF share creations after removing contemporaneous market price and NAV premium reactions. Three fixed index proxies: official 510300/510500 market-scale estimate validated vs exact clearing shares, direct SZSE159915. Use actual official NAV premium and actual raw price total returns, correct 510500 clearing split Aug26. Fit same-day log share change to same-day price return, prior price momentum, premium level/change, past realized volatility, observed full market breadth and prior share change using fixed ridge alpha10 and past-year training only. All flow residuals 2022-26 generated strictly out of each annual training sample; residual lag2 before next open (lag1 sensitivity). Raw share change vs unexpected creation 5/20d aggregates, cross-date ETF ranking and absolute trend/residual absorption, compare same active prior price controls, fixed 5/12/20 nonoverlap clocks, 20/40bp costs. Return models training only strictly previously produced residual labels matured (train through past year; test 2023-26). No tune, no synthetic NAV, no actual fills or trades.',mechanism='ETF share growth may be arbitrage or performance-reactive rather than informed capital. Residual is model error, not proof of investor intent or money amount. A positive result must hold both clocks/lag2, absolute net and matched price, prior/future time and family-wise robustness; no independence of same-index or same-day ETF samples.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});D=sorted(N.date.unique());di={d:j for j,d in enumerate(D)};codes=['510300','510500','159915'];n=len(D)
def mat(k):return N.pivot(index='date',columns='code',values=k).reindex(index=D,columns=codes).to_numpy()
op=mat('market_adj_open');px=mat('market_adj');prem=mat('premium');logp=np.log(px);ret=np.vstack([np.full((1,3),np.nan),np.diff(logp,axis=0)]);B=pd.read_csv(R/'data/daily_breadth.csv');B=B[B.excluded_group==-1].set_index('date').reindex(D);b5=B.b5.to_numpy();b20=B.b20.to_numpy()
S=pd.read_csv(SS/'estimated_shares.csv',dtype={'code':str});s0=S.pivot(index='date',columns='code',values='estimated_shares').reindex(D)[['510300','510500']].to_numpy();s0[di['2022-08-26']:,1]/=1.14539;g=pd.read_csv(SZ/'159915_daily.csv').set_index('date').reindex(D).shares.to_numpy();shares=np.column_stack([s0,g]);f=np.log(shares);flow=np.vstack([np.full((1,3),np.nan),np.diff(f,axis=0)]);feat=[]
for j in range(65,n):
 for k,c in enumerate(codes):
  z=[ret[j,k],logp[j-1,k]-logp[j-6,k],logp[j-1,k]-logp[j-21,k],prem[j,k],prem[j,k]-prem[j-1,k],np.std(ret[j-20:j,k],ddof=1),b5[j],b20[j],flow[j-1,k],f[j-1,k]-f[j-6,k],flow[j,k]]
  if np.isfinite(z).all():feat.append(dict(date=D[j],index=j,year=int(D[j][:4]),code=c,r0=z[0],r5=z[1],r20=z[2],premium=z[3],premium_change=z[4],sigma=z[5],b5=z[6],b20=z[7],lag_flow=z[8],pastflow5=z[9],actual_flow=z[10]))
F=pd.DataFrame(feat);cols=['r0','r5','r20','premium','premium_change','sigma','b5','b20','lag_flow','pastflow5'];out=[];coef=[];diagnostic=[]
for yr in range(2022,2027):
 for c,X in F.groupby('code'):
  V=X[X.year==yr];T=X[X.year<yr];assert len(T)>=200
  sc=StandardScaler().fit(T[cols]);fit=Ridge(alpha=10).fit(sc.transform(T[cols]),T.actual_flow);pred=fit.predict(sc.transform(V[cols]));trainres=T.actual_flow-fit.predict(sc.transform(T[cols]));sig=float(trainres.std(ddof=1));assert sig>0;W=V[['date','index','year','code','actual_flow']].copy();W['expected_flow']=pred;W['surprise']=W.actual_flow-pred;W['surprise_sigma']=W.surprise/sig;out.append(W)
  for k,col in enumerate(cols):coef.append(dict(year=yr,code=c,feature=col,coefficient=float(fit.coef_[k]),train_sd=float(sc.scale_[k]),train_dates=len(T)))
  e=V.actual_flow.to_numpy();base=np.full(len(V),T.actual_flow.mean());diagnostic.append(dict(year=yr,code=c,dates=len(V),actual_mean=e.mean(),predicted_mean=pred.mean(),mse=float(np.mean((e-pred)**2)),mse_constant=float(np.mean((e-base)**2)),r2_vs_constant=1-float(np.sum((e-pred)**2)/np.sum((e-base)**2)),corr=np.corrcoef(e,pred)[0,1]))
A=pd.concat(out,ignore_index=True);A.to_csv(O/'flow_residual_daily.csv',index=False);pd.DataFrame(coef).to_csv(O/'flow_coefficients.csv',index=False);pd.DataFrame(diagnostic).to_csv(O/'flow_forecast_summary.csv',index=False);sur=A.pivot(index='date',columns='code',values='surprise_sigma').reindex(index=D,columns=codes).to_numpy()
# Strictly prior-dated residual features. All three assets complete at decision.
rows=[];features=[]
for lag in [1,2]:
 for j in range(65,n-20):
  t=j-lag;p=j-1;r5=px[p]/px[p-5]-1;r20=px[p]/px[p-20]-1;raw5=f[t]-f[t-5];raw20=f[t]-f[t-20];s5=np.sum(sur[t-4:t+1],axis=0)/np.sqrt(5);s20=np.sum(sur[t-19:t+1],axis=0)/np.sqrt(20)
  if not np.isfinite(np.r_[s5,s20,raw5,raw20,r5,r20]).all():continue
  zprice=int(np.argmax(r20));low=int(np.argmin(r5))
  def pick(mask,score):return int(np.argmax(np.where(mask,score,-np.inf))) if mask.any() else -1
  arms={'surprise_leader':(int(np.argmax(s20)),zprice),'surprise_loser':(int(np.argmin(s20)),zprice),'raw_flow_leader':(int(np.argmax(raw20)),zprice),'momentum':(zprice,zprice),'surprise_continuation':(pick((r20>0)&(s20>.5),s20),zprice),'raw_continuation':(pick((r20>0)&(raw20>.01),raw20),zprice),'surprise_absorption':(pick((r5<-.02)&(s5>.5),s5),low),'raw_absorption':(pick((r5<-.02)&(raw5>.005),raw5),low),'opposite_absorption':(pick((r5<-.02)&(s5<-.5),-s5),low)}
  for h in [5,12,20]:
   rr=op[j+h]/op[j]-1;rel=rr-rr.mean()
   for k,c in enumerate(codes):features.append(dict(date=D[j],index=j,year=int(D[j][:4]),lag=lag,h=h,code=c,r5=r5[k],r20=r20[k],raw5=raw5[k],raw20=raw20[k],sur5=s5[k],sur20=s20[k],premium=prem[t,k],realized_vol=np.std(ret[p-19:p+1,k],ddof=1),b5=b5[p],b20=b20[p],future_rel=rel[k],future_raw=rr[k]))
   for off in [0,(h+6)//2]:
    if (j-65-off)%(h+6):continue
    for cost,fee in [('normal',.002),('pressure',.004)]:
     r=rr-fee
     for name,(k,b) in arms.items():rows.append(dict(date=D[j],lag=lag,h=h,clock=off,cost=cost,arm=name,active=k>=0,net=float(r[k]) if k>=0 else 0.,same_price=float(r[b]) if k>=0 else 0.,delta=float(r[k]-r[b]) if k>=0 else 0.,same_equal=float(r.mean()) if k>=0 else 0.,target=codes[k] if k>=0 else 'cash'))
Z=pd.DataFrame(rows);Z.to_csv(O/'rank_paths.csv',index=False);T=pd.DataFrame(features);T.to_csv(O/'return_features.csv',index=False);out=[];boots=[]
for key,X in Z.groupby(['lag','h','clock','cost','arm']):
 for pe,Y in [('all',X),('2022',X[X.date<'2023-01-01']),('early',X[(X.date>='2023-01-01')&(X.date<'2024-01-01')]),('recent',X[(X.date>='2024-01-01')&(X.date<'2026-08-07')]),('late',X[X.date>='2026-08-07'])]:
  if Y.empty:continue
  q=Y.delta.to_numpy();out.append(dict(lag=key[0],h=key[1],clock=key[2],cost=key[3],arm=key[4],period=pe,dates=len(Y),active=int(Y.active.sum()),net=Y.net.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,delta_equal=(Y.net-Y.same_equal).mean()))
  if len(Y)>=8:
   g=pd.DataFrame(dict(block=Y.date.map(di)//60,delta=q)).groupby('block').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(g),(5000,len(g)));a0=g[ix].sum(1);b0=a0[:,0]/a0[:,1];boots.append(dict(lag=key[0],h=key[1],clock=key[2],cost=key[3],arm=key[4],period=pe,dates=len(Y),lo=np.quantile(b0,.025),hi=np.quantile(b0,.975)))
U=pd.DataFrame(out);U.to_csv(O/'rank_summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'rank_block.csv',index=False)
# Annual expanding return model; supervised prediction uses only mature prior *out-of-sample produced* residual features.
forecast=[];mod={'price':['r5','r20','realized_vol','b5','b20','premium'],'price_raw':['r5','r20','realized_vol','b5','b20','premium','raw5','raw20'],'price_surprise':['r5','r20','realized_vol','b5','b20','premium','sur5','sur20'],'full':['r5','r20','realized_vol','b5','b20','premium','raw5','raw20','sur5','sur20']}
for (lag,h),X in T.groupby(['lag','h']):
 for yr in range(2023,2027):
  V=X[X.year==yr].copy();j0=int(V['index'].min());U0=X[(X.year<yr)&(X['index']+h<j0)];assert len(U0)>300
  for name,cols0 in mod.items():
   sc=StandardScaler().fit(U0[cols0]);fit=Ridge(alpha=10).fit(sc.transform(U0[cols0]),U0.future_rel);V[name]=fit.predict(sc.transform(V[cols0]))
  for d,W in V.groupby('date'):
   assert len(W)==3
   row=dict(date=d,year=yr,lag=lag,h=h,train_dates=U0.date.nunique())
   for name in mod:
    q=W[name].to_numpy();r=W.future_rel.to_numpy();k=int(np.argmax(q));row[name+'_mse']=float(np.mean((q-r)**2));row[name+'_rank_ic']=float(pd.Series(q).corr(pd.Series(r),method='spearman'));row[name+'_top_net']=float(W.future_raw.iloc[k]-.002);row[name+'_top_excess']=float(r[k])
   forecast.append(row)
P=pd.DataFrame(forecast);P.to_csv(O/'return_predictions.csv',index=False);out=[]
for key,X in P.groupby(['lag','h']):
 for pe,Y in [('all',X)]+[(str(y),X[X.year==y]) for y in sorted(X.year.unique())]:
  for name in mod:out.append(dict(lag=key[0],h=key[1],period=pe,model=name,dates=len(Y),mse=Y[name+'_mse'].mean(),rank_ic=Y[name+'_rank_ic'].mean(),top_net=Y[name+'_top_net'].mean(),top_excess=Y[name+'_top_excess'].mean(),delta_price=(Y[name+'_top_net']-Y.price_top_net).mean()))
J=pd.DataFrame(out);J.to_csv(O/'return_model_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(daily_flow_fit_rows=len(F),oos_residual_rows=len(A),oos_residual_dates=A.date.nunique(),rank_paths=len(Z),return_forecast_dates=P.date.nunique(),return_forecast_rows=len(P)),indent=2));print(pd.DataFrame(diagnostic).groupby('code')[['r2_vs_constant','corr']].mean().round(4).to_string());print(J.query("lag==2 and period=='all'").round(6).to_string(index=False));print(pd.read_csv(O/'rank_summary.csv').query("period=='all' and lag==2 and h==12 and cost=='pressure'")[['clock','arm','dates','active','net','delta','trim3']].round(5).to_string(index=False),flush=True)

