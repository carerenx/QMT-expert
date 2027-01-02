from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_daily_state_transition_forecast_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='true 1697 market-wide daily state source and verified 510300 raw-adjusted ETF; supervised annual walk-forward transition forecast, compare past-only climatology, simple price logistic, price + actual point-in-time market breadth, and price + breadth + dispersion/liquidity. No price or label after decision enters features; only labels whose horizon fully matured before each annual test fit, fixed L2 ridge (10 on raw training sum loss) no hyperparameter search.',labels='h=5/20: future market breadth_h at t+h >=60% (broad upside) and <=40% (broad downside), plus future ETF adjusted close return<−3% (5d) or −6% (20d) as risk tail. Predict state transition not actual portfolio return. Train on 2020 and prior years, all 2021–26 OOT, separate late after Aug6. Overlapping labels use 20/60-day block confidence, not independent daily count.',features='ETF prior5/20/60 log returns, past20/60 daily volatility ratio, drawdown20; true breadth1/5/20 and 5-day change; median daily cross section, dispersion, extreme down and log market amount vs prior20 median. All known at current close. Standardize each year only on prior training.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
B=pd.read_csv(U/'daily_breadth_aggregate.csv',parse_dates=['date']);B=B[B.excluded_group==-1].set_index('date').sort_index();d=B.index;assert len(d)==1697
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F']['510300'].reindex(d);assert len(F)==1697 and F.adj.notna().all()
x=pd.DataFrame(index=d);z=np.log(F.adj);r=z.diff();x['r5']=z-z.shift(5);x['r20']=z-z.shift(20);x['r60']=z-z.shift(60);x['v20']=r.rolling(20,min_periods=20).std();x['vratio']=x.v20/r.rolling(60,min_periods=60).std();x['dd20']=z-z.rolling(20,min_periods=20).max()
for f in ['b1','b5','b20']:x[f]=B[f]
x['b5change']=B.b5-B.b5.shift(5);x['med1']=B.median_r1;x['disp']=B.dispersion;x['extdn']=B.extreme_down;x['amount_rel']=np.log(B.total_amount/B.total_amount.shift(1).rolling(20,min_periods=20).median())
x['date']=d.strftime('%Y-%m-%d');x.to_csv(O/'features.csv',index=False);models={'price':['r5','r20','r60','v20','vratio','dd20'],'breadth':['r5','r20','r60','v20','vratio','dd20','b1','b5','b20','b5change'],'full':['r5','r20','r60','v20','vratio','dd20','b1','b5','b20','b5change','med1','disp','extdn','amount_rel']}
def sigmoid(z):return 1/(1+np.exp(-np.clip(z,-35,35)))
def fit(X,y):
 X=np.c_[np.ones(len(X)),X];p=X.shape[1];b=np.zeros(p);b[0]=np.log((y.mean()+1e-5)/(1-y.mean()+1e-5));ridge=np.diag(np.r_[0.,np.repeat(10.,p-1)])
 for _ in range(30):
  q=sigmoid(X@b);w=np.maximum(q*(1-q),1e-7);g=X.T@(q-y)+ridge@b;H=(X.T*w)@X+ridge;v=np.linalg.solve(H,g);b-=v
  if np.max(abs(v))<1e-8:break
 return b
def loss(y,p):
 p=np.clip(p,1e-6,1-1e-6);return -y*np.log(p)-(1-y)*np.log(1-p)
out=[];weights=[]
for h in [5,20]:
 broad=B['b'+str(h)].shift(-h);fr=F.adj.shift(-h)/F.adj-1
 labels={'broad_up':np.where(broad.notna(),broad>=.6,np.nan),'broad_down':np.where(broad.notna(),broad<=.4,np.nan),'price_tail':np.where(fr.notna(),fr<(-.03 if h==5 else -.06),np.nan)}
 for lab,y0 in labels.items():
  Y=np.asarray(y0,float);ok=np.isfinite(Y)&np.isfinite(x[models['full']].to_numpy()).all(1)
  for yr in range(2021,2027):
   i0=np.flatnonzero(d.year==yr)[0];train=np.flatnonzero(ok&(np.arange(len(d))+h<i0));test=np.flatnonzero(ok&(d.year==yr))
   assert len(train)>=100 and len(test)>0 and train.max()+h<test.min()
   y=Y[train];t=Y[test];base=float((y.sum()+1)/(len(y)+2));pdata={'climate':np.repeat(base,len(test))}
   for nm,features in models.items():
    A=x[features].to_numpy(float);mu=A[train].mean(0);sd=np.maximum(A[train].std(0),1e-9);atr=np.clip((A[train]-mu)/sd,-6,6);ate=np.clip((A[test]-mu)/sd,-6,6);coef=fit(atr,y);pred=sigmoid(np.c_[np.ones(len(test)),ate]@coef);pdata[nm]=pred
    weights.extend(dict(h=h,label=lab,year=yr,model=nm,feature=f,coefficient=float(v)) for f,v in zip(['intercept']+features,coef))
   for k,i in enumerate(test):out.append(dict(h=h,label=lab,date=str(d[i].date()),year=yr,train=len(train),maturity=str(d[train[-1]+h].date()),truth=int(t[k]),**{m:float(v[k]) for m,v in pdata.items()}))
P=pd.DataFrame(out);P.to_csv(O/'predictions.csv',index=False);pd.DataFrame(weights).to_csv(O/'weights.csv',index=False);rows=[];boots=[];cal=[]
for (h,lab),W in P.groupby(['h','label']):
 for pe,X in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]+[(str(y),W[W.year==y]) for y in range(2021,2027)]:
  if X.empty:continue
  y=X.truth.to_numpy();n=len(y);p0=X.price.to_numpy()
  for nm in ['climate','price','breadth','full']:
   p=X[nm].to_numpy();ll=loss(y,p);br=(p-y)**2
   ranks=pd.Series(p).rank().to_numpy();n1=y.sum();n0=n-n1;auc=(ranks[y==1].sum()-n1*(n1+1)/2)/(n1*n0) if n1*n0 else np.nan
   rows.append(dict(h=h,label=lab,period=pe,model=nm,dates=n,actual_rate=y.mean(),prob_mean=p.mean(),brier=br.mean(),logloss=ll.mean(),brier_diff_price=(br-(p0-y)**2).mean(),logloss_diff_price=(ll-loss(y,p0)).mean(),auc=auc))
   if pe in ['all','recent','late'] and nm in ['breadth','full'] and n>=20:
    z=loss(y,p0)-ll
    rng=np.random.default_rng(20270102)
    for b in [20,60]:
     ii=((rng.integers(0,n,size=(5000,int(np.ceil(n/b))))[:,:,None]+np.arange(b))%n).reshape(5000,-1)[:,:n];v=z[ii].mean(1);boots.append(dict(h=h,label=lab,period=pe,model=nm,block=b,dates=n,improvement=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
   if pe=='all':
    X0=pd.DataFrame(dict(y=y,p=p));X0['bin']=pd.cut(p,np.linspace(0,1,11),include_lowest=True); 
    for key,V in X0.groupby('bin',observed=True):cal.append(dict(h=h,label=lab,model=nm,bin=str(key),n=len(V),actual=V.y.mean(),prob=V.p.mean()))
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);pd.DataFrame(cal).to_csv(O/'calibration.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(prediction_rows=len(P),dates=P.date.nunique(),source_sha=hashlib.sha256((U/'daily_breadth_aggregate.csv').read_bytes()).hexdigest(),models=list(models)+['climate']),indent=2));print(S[(S.period=='all')&(S.model.isin(['price','breadth','full']))].round(5).to_string(index=False),flush=True);print(S[(S.period=='late')&(S.model.isin(['price','breadth','full']))].round(5).to_string(index=False),flush=True)

