from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
R=Path.cwd();O=R/'research/dot_etf_premium_creation_leadlag_20270102';O.mkdir(parents=True,exist_ok=True);SS=R/'research/dot_sse_etf_size_history_alt_20270102';SZ=R/'research/dot_szse_etf_share_history_20270102'
protocol=dict(scope='Lead-lag diagnostic of ETF premium and clearing share creations as possible arbitrage/passive demand response rather than equity directional signal. Three verified NAV/market price paths, 510300/510500 official market-scale share estimates and direct 159915 clearing shares; source start 2020-12-18 for first two, normalize 510500 split Aug26. Same-day clearing timestamp and NAV after close, contemporaneous correlation does not establish causal order. At decision after conservative 2-day lag, fixed premium >=25bp or <=-25bp, severe 100bp diagnostic; first event after 10 quiet prior sessions no overlapping premium episodes. Future 1/3/5/10 share changes, premium convergence, next-lag actual open-to-open net ETF return20bp; same-year three nearest non-event dates matched on contemporaneous price return, prior5 return, prior20 volatility and prior5 share flow, outside +/-10 days of event, no future-return match. Annual expanding ridge fixed alpha10 models forecast next5 share flows and next5 ETF returns given lag2 known premium/flow vs price/flow baseline; matured labels only, 2022-26 holdout. No causal investor attribution, no intraday IOPV or execution claim.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});D=sorted(N.date.unique());codes=['510300','510500','159915'];di={d:j for j,d in enumerate(D)};n=len(D)
def mat(k):return N.pivot(index='date',columns='code',values=k).reindex(index=D,columns=codes).to_numpy()
px=mat('market_adj');op=mat('market_adj_open');prem=mat('premium');logp=np.log(px);r=np.vstack([np.full((1,3),np.nan),np.diff(logp,axis=0)])
S=pd.read_csv(SS/'estimated_shares.csv',dtype={'code':str});v=S.pivot(index='date',columns='code',values='estimated_shares').reindex(D)[['510300','510500']].to_numpy();v[di['2022-08-26']:,1]/=1.14539;g=pd.read_csv(SZ/'159915_daily.csv').set_index('date').reindex(D).shares.to_numpy();F=np.log(np.column_stack([v,g]));flow=np.vstack([np.full((1,3),np.nan),np.diff(F,axis=0)]);corr=[]
for k,c in enumerate(codes):
 for pe,mask in [('all',np.ones(n,bool)),('early',np.array(D)<'2024-01-01'),('recent',np.array(D)>='2024-01-01')]:
  for lead in range(-5,6):
   x=np.arange(30,n-10);y=x+lead;a=prem[x,k];b=flow[y,k];rp=r[x,k];rq=r[y,k];valid=mask[x]&np.isfinite(np.c_[a,b,rp,rq]).all(1);a=a[valid];b=b[valid];rp=rp[valid];rq=rq[valid];U=np.column_stack([np.ones(len(a)),rp,rq]);ra=a-U@np.linalg.lstsq(U,a,rcond=None)[0];rb=b-U@np.linalg.lstsq(U,b,rcond=None)[0];corr.append(dict(code=c,period=pe,flow_lead_days=lead,dates=len(a),raw_corr=np.corrcoef(a,b)[0,1],return_adjusted_corr=np.corrcoef(ra,rb)[0,1]))
pd.DataFrame(corr).to_csv(O/'leadlag_corr.csv',index=False)
feat=[];events=[];matched=[]
for k,c in enumerate(codes):
 # Feature matching pool with available prior data, premium neutral. Data through t known, future outcomes excluded from matching.
 X=[]
 for j in range(65,n-12):
  v=[r[j,k],logp[j,k]-logp[j-5,k],np.std(r[j-19:j+1,k],ddof=1),F[j,k]-F[j-5,k]];p=prem[j,k]
  if np.isfinite(v).all():X.append(dict(j=j,date=D[j],year=int(D[j][:4]),ret=v[0],past5=v[1],vol20=v[2],flow5=v[3],premium=p))
 X=pd.DataFrame(X).set_index('j');cols=['ret','past5','vol20','flow5']
 for j,x in X.iterrows():
  p=x.premium
  if abs(p)<.0025 or (abs(prem[j-10:j,k])>=.0025).any():continue
  kind='premium' if p>=.0025 else 'discount';Y=X[(X.year==x.year)&(X.premium.abs()<.0025)&(np.abs(X.index-j)>10)]
  if len(Y)<3:continue
  scale=Y[cols].std().to_numpy();scale=np.where(scale>1e-12,scale,1.);dist=np.sum(((Y[cols].to_numpy()-x[cols].to_numpy(float))/scale)**2,axis=1);pick=Y.iloc[np.argsort(dist)[:3]].index.to_numpy(int)
  for h in [1,3,5,10]:
   # Later 2-day decision: compare share and price over the executable interval after knowledge lag.
   t=j+2;ex=t+h;f0=F[ex,k]-F[t-1,k];rr=op[ex,k]/op[t,k]-1-.002;conv=prem[ex,k]-prem[t,k]
   control_flow=np.mean([F[a+2+h,k]-F[a+1,k] for a in pick]);control_ret=np.mean([op[a+2+h,k]/op[a+2,k]-1-.002 for a in pick]);control_conv=np.mean([prem[a+2+h,k]-prem[a+2,k] for a in pick])
   if not np.isfinite([f0,rr,conv,control_flow,control_ret,control_conv]).all():continue
   events.append(dict(code=c,date=D[j],kind=kind,severe=abs(p)>.01,h=h,signal_premium=p,lag2_premium=prem[t,k],future_flow=f0,control_flow=control_flow,delta_flow=f0-control_flow,net=rr,control_net=control_ret,delta_net=rr-control_ret,premium_change=conv,control_premium_change=control_conv,matched_dates=' '.join(D[a] for a in pick)))
 # Forecast features at lag2, mature prior data; label future5.
 for t in range(65,n-5):
  j=t-2;z=[r[j,k],logp[j,k]-logp[j-5,k],logp[j,k]-logp[j-20,k],np.std(r[j-19:j+1,k],ddof=1),F[j,k]-F[j-5,k],F[j,k]-F[j-20,k],prem[j,k],prem[j,k]-prem[j-5,k],F[t+4,k]-F[t-1,k],op[t+5,k]/op[t,k]-1-.002]
  if np.isfinite(z).all():feat.append(dict(code=c,date=D[t],index=t,year=int(D[t][:4]),r0=z[0],r5=z[1],r20=z[2],vol=z[3],flow5=z[4],flow20=z[5],premium=z[6],premium5=z[7],future_flow=z[8],future_ret=z[9]))
E=pd.DataFrame(events);E.to_csv(O/'premium_episode_matches.csv',index=False);out=[]
for (c,k,h),X in E.groupby(['code','kind','h']):
 for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[X.date>='2024-01-01'])]:
  if Y.empty:continue
  a=Y.delta_flow.to_numpy();b=Y.delta_net.to_numpy();out.append(dict(code=c,kind=k,h=h,period=pe,dates=len(Y),severe=int(Y.severe.sum()),signal_premium=Y.signal_premium.mean(),lag2_premium=Y.lag2_premium.mean(),flow=Y.future_flow.mean(),control_flow=Y.control_flow.mean(),delta_flow=a.mean(),trim_flow=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,net=Y.net.mean(),delta_net=b.mean(),trim_net=np.sort(b)[:-3].mean() if len(b)>3 else np.nan,premium_change=Y.premium_change.mean()))
U=pd.DataFrame(out);U.to_csv(O/'episode_summary.csv',index=False)
T=pd.DataFrame(feat);forecast=[];models={'price':['r0','r5','r20','vol'],'price_flow':['r0','r5','r20','vol','flow5','flow20'],'price_flow_premium':['r0','r5','r20','vol','flow5','flow20','premium','premium5']}
for c,X in T.groupby('code'):
 for year in range(2022,2027):
  Y=X[X.year==year];j0=Y['index'].min();V=X[(X.year<year)&(X['index']+5<j0)];assert len(V)>200
  for target in ['future_flow','future_ret']:
   a=V[target].to_numpy();b=Y[target].to_numpy()
   for m,cols0 in models.items():
    sc=StandardScaler().fit(V[cols0]);fit=Ridge(alpha=10).fit(sc.transform(V[cols0]),a);p=fit.predict(sc.transform(Y[cols0]));forecast.append(dict(code=c,year=year,target=target,model=m,dates=len(Y),mse=np.mean((p-b)**2),mse_constant=np.mean((a.mean()-b)**2),corr=np.corrcoef(p,b)[0,1]))
Q=pd.DataFrame(forecast);Q.to_csv(O/'forecast_yearly.csv',index=False);agg=Q.assign(sse=Q.mse*Q.dates,base_sse=Q.mse_constant*Q.dates).groupby(['code','target','model'])[['dates','sse','base_sse']].sum().reset_index();agg['mse']=agg.sse/agg.dates;agg['r2_vs_constant']=1-agg.sse/agg.base_sse;agg.to_csv(O/'forecast_aggregate.csv',index=False);(O/'result.json').write_text(json.dumps(dict(leadlag_rows=len(corr),matched_episode_paths=len(E),unique_events=E[['code','date']].drop_duplicates().shape[0],forecast_rows=len(Q)),indent=2));print(U.query("period=='all' and h==5")[['code','kind','dates','signal_premium','lag2_premium','delta_flow','trim_flow','delta_net','trim_net']].round(5).to_string(index=False));print(agg[['code','target','model','dates','mse','r2_vs_constant']].round(6).to_string(index=False),flush=True)

