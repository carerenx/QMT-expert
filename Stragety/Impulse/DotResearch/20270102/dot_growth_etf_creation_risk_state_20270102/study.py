from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss,brier_score_loss,roc_auc_score
R=Path.cwd();P=R/'research/dot_szse_etf_share_history_20270102';O=R/'research/dot_growth_etf_creation_risk_state_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Official SZSE listed 159915 post-clearing shares, full 1697 dates 2020-26, no relevant split after2020. Exchange listed shares not exact issuer total: 2026Q3 exchange20,609,454,900 vs issuer20,615,471,290, 0.029% difference. No inference about specific buyers or net cash in-kind. Use shares lag2 conservative, lag1 sensitivity, price/breadth lag1. Predict growth ETF future downside tail (5d entry-open to subsequent minimum daily close loss<=-4%, 20d<=-8%) and positive net open-to-open return (>20bp cost) from observed prior features. Annual expanding train through matured previous labels only, test2022-2026 untouched within this analysis; no hyperparam tune. Logistic L2 C=.1 fixed, price-only vs +actual full-market breadth vs +share1/5/20 and price×shares, climatology. Forecast logloss/Brier/AUC +60-trading-day block paired difference. Simple price/share quadrants +/-2% price5 and +/-0.5% share5, fixed 5/12/20 two clocks, actual open to open 20/40bp proxy, no actual order. Non-independent historical evidence; annual tests not strategy promotion.',issuer='https://cdn.efunds.com.cn/owch/data/bulletin/20261027/%E6%98%93%E6%96%B9%E8%BE%BE%E5%88%9B%E4%B8%9A%E6%9D%BF%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%912026%E5%B9%B4%E7%AC%AC3%E5%AD%A3%E5%BA%A6%E6%8A%A5%E5%91%8A.pdf',source='https://www.szse.cn/market/fund/volume/etf/index.html')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});N=N[N.code=='159915'].sort_values('date').reset_index(drop=True);D=N.date.tolist();S=pd.read_csv(P/'159915_daily.csv',dtype={'code':str}).set_index('date').reindex(D);assert len(S)==1697 and S.shares.notna().all() and S.code.eq('159915').all();shares=S.shares.to_numpy();px=N.market_adj.to_numpy();op=N.market_adj_open.to_numpy();B=pd.read_csv(R/'data/daily_breadth.csv');B=B[B.excluded_group==-1].set_index('date').reindex(D);b5=B.b5.to_numpy();b20=B.b20.to_numpy();di={d:j for j,d in enumerate(D)};logp=np.log(px);logs=np.log(shares);ret=np.r_[np.nan,np.diff(logp)]
issuer=20615471290.;exchange=float(S.loc['2026-09-30','shares']);pd.DataFrame([dict(date='2026-09-30',exchange_shares=exchange,issuer_total_shares=issuer,relative_difference=exchange/issuer-1)]).to_csv(O/'issuer_scope_check.csv',index=False)
q=S.reset_index()[['date','shares']].copy();q['one_day_change']=q.shares.pct_change();q.loc[q.one_day_change.abs()>=.1].to_csv(O/'extreme_creations.csv',index=False)
feat=[]
for j in range(65,len(D)-20):
 p=j-1;f0=np.array([logp[p]-logp[p-1],logp[p]-logp[p-5],logp[p]-logp[p-20],np.std(ret[p-19:p+1],ddof=1),px[p]/px[p-20:p+1].max()-1]);br=np.array([b5[p],b20[p]])
 if not np.isfinite(np.r_[f0,br]).all():continue
 for lag in [1,2]:
  t=j-lag;fl=np.array([logs[t]-logs[t-1],logs[t]-logs[t-5],logs[t]-logs[t-20]]);interaction=f0[1]*fl[1]
  for h,thr in [(5,-.04),(20,-.08)]:
   net=op[j+h]/op[j]-1-.002;tail=float(np.min(px[j:j+h]/op[j]-1));feat.append(dict(date=D[j],index=j,year=int(D[j][:4]),lag=lag,h=h,r1=f0[0],r5=f0[1],r20=f0[2],sigma20=f0[3],drawdown20=f0[4],b5=br[0],b20=br[1],flow1=fl[0],flow5=fl[1],flow20=fl[2],interaction=interaction,tail=int(tail<=thr),positive=int(net>0),actual_net=net,actual_tail=tail))
F=pd.DataFrame(feat);F.to_csv(O/'features.csv',index=False);pred=[];models={'price':['r1','r5','r20','sigma20','drawdown20'],'price_breadth':['r1','r5','r20','sigma20','drawdown20','b5','b20'],'price_breadth_shares':['r1','r5','r20','sigma20','drawdown20','b5','b20','flow1','flow5','flow20','interaction']}
for (lag,h),X in F.groupby(['lag','h']):
 for yr in range(2022,2027):
  V=X[X.year==yr];j0=int(V['index'].min());T=X[(X.year<yr)&(X['index']+h<j0)];assert len(T)>250 and (T['index']+h<j0).all()
  for target in ['tail','positive']:
   y=T[target].to_numpy();actual=V[target].to_numpy();p0=(y.sum()+1)/(len(y)+2)
   modelpred={'climatology':np.full(len(V),p0)}
   for name,cols in models.items():
    scaler=StandardScaler().fit(T[cols]);fit=LogisticRegression(C=.1,solver='lbfgs',max_iter=2000).fit(scaler.transform(T[cols]),y);modelpred[name]=fit.predict_proba(scaler.transform(V[cols]))[:,1]
   for k,z in enumerate(V.itertuples()):
    row=dict(date=z.date,lag=lag,h=h,year=yr,target=target,actual=int(actual[k]),train_dates=len(T))
    for name,p in modelpred.items():
     pp=float(np.clip(p[k],1e-8,1-1e-8));row[name]=pp;row[name+'_loss']=-(actual[k]*np.log(pp)+(1-actual[k])*np.log(1-pp));row[name+'_brier']=(pp-actual[k])**2
    pred.append(row)
P0=pd.DataFrame(pred);P0.to_csv(O/'forecast_predictions.csv',index=False);out=[];boot=[]
for key,X in P0.groupby(['lag','h','target']):
 for per,Y in [('all',X)]+[(str(y),X[X.year==y]) for y in sorted(X.year.unique())]:
  for m in ['climatology',*models]:
   out.append(dict(lag=key[0],h=key[1],target=key[2],period=per,model=m,dates=len(Y),positive=Y.actual.mean(),logloss=Y[m+'_loss'].mean(),brier=Y[m+'_brier'].mean(),auc=roc_auc_score(Y.actual,Y[m]) if Y.actual.nunique()>1 else np.nan,delta_price=Y[m+'_loss'].mean()-Y.price_loss.mean(),delta_breadth=Y[m+'_loss'].mean()-Y.price_breadth_loss.mean()))
  v=Y.price_breadth_shares_loss-Y.price_breadth_loss;g=pd.DataFrame(dict(block=Y.date.map(di)//60,delta=v)).groupby('block').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(g),(5000,len(g))) if len(g)>1 else np.zeros((1,1),int);z=g[ix].sum(1);b=z[:,0]/z[:,1];boot.append(dict(lag=key[0],h=key[1],target=key[2],period=per,dates=len(Y),delta=v.mean(),lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
U=pd.DataFrame(out);U.to_csv(O/'forecast_summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'forecast_block.csv',index=False)
# Fixed clock state return proxy, no forecast-driven trading.
out=[];daily=[]
for lag in [1,2]:
 for j in range(65,len(D)-20):
  p=j-1;t=j-lag;r=px[p]/px[p-5]-1;fl=shares[t]/shares[t-5]-1;state='absorb' if r<-.02 and fl>.005 else 'flight' if r<-.02 and fl<-.005 else 'expand' if r>.02 and fl>.005 else 'distribute' if r>.02 and fl<-.005 else 'neutral'
  for h in [5,12,20]:
   for off in [0,(h+6)//2]:
    if (j-65-off)%(h+6):continue
    for cost,fee in [('normal',.002),('pressure',.004)]:
     rr=op[j+h]/op[j]-1-fee;daily.append(dict(date=D[j],lag=lag,h=h,clock=off,cost=cost,state=state,past5=r,flow5=fl,net=rr))
W=pd.DataFrame(daily);W.to_csv(O/'state_paths.csv',index=False)
for key,X in W.groupby(['lag','h','clock','cost','state']):
 for per,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<'2026-08-07')]),('late',X[X.date>='2026-08-07'])]:
  if Y.empty:continue
  z=Y.net.to_numpy();out.append(dict(lag=key[0],h=key[1],clock=key[2],cost=key[3],state=key[4],period=per,dates=len(Y),net=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,positive=(z>0).sum()))
pd.DataFrame(out).to_csv(O/'state_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_dates=len(S),feature_rows=len(F),forecast_rows=len(P0),state_paths=len(W),issuer_scope_difference=exchange/issuer-1,share_source_sha=hashlib.sha256((P/'159915_daily.csv').read_bytes()).hexdigest()),indent=2))
print(U.query("period=='all' and lag==2")[['h','target','model','dates','logloss','brier','auc','delta_breadth']].round(5).to_string(index=False));print(pd.read_csv(O/'forecast_block.csv').query("period=='all'").round(6).to_string(index=False));print(pd.DataFrame(out).query("lag==2 and h==12 and cost=='pressure' and period=='all'").round(5).to_string(index=False),flush=True)

