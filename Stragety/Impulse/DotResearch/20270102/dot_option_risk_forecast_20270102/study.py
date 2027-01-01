from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_option_risk_forecast_20270102';O.mkdir(exist_ok=True);U=R/'dot_sse_option_daily_20270102';man=json.loads((U/'source_manifest.json').read_text());assert len(man)==1697
rows=[];agg=[]
for z in man:
 p=U/'raw'/(z['date']+'.json');raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==z['sha256'];t=raw.decode('utf8');q=json.loads(t[t.index('{'):t.rindex('}')+1])['result'];assert len(q)==z['rows'];parsed=[]
 def num(v):return float(v.replace(',',''))
 for x in q:
  assert x['TRADE_DATE'].replace('-','')==z['date'];cv=num(x['CALL_VOLUME']);pv=num(x['PUT_VOLUME']);co=num(x['LEAVES_CALL_QTY']);po=num(x['LEAVES_PUT_QTY']);assert cv+pv==num(x['TOTAL_VOLUME']) and co+po==num(x['LEAVES_QTY'])
  actual=num(x['CP_RATE']) if x['CP_RATE'] not in ['-',''] else np.nan
  if cv>0 and np.isfinite(actual):assert abs(100*pv/cv-actual)<=.0051,(z['date'],x['SECURITY_CODE'],actual,100*pv/cv)
  parsed.append(dict(date=x['TRADE_DATE'],code=x['SECURITY_CODE'],call_volume=cv,put_volume=pv,call_oi=co,put_oi=po,pcr=pv/cv if cv>0 else np.nan,oi_pcr=po/co if co>0 else np.nan))
 Q=pd.DataFrame(parsed);rows.extend(parsed);Q=Q[Q.code.isin(['510050','510300'])];assert len(Q)==2 and (Q[['call_volume','put_volume','call_oi','put_oi']]>0).all().all();a=Q.sum(numeric_only=True);x=Q.set_index('code');agg.append(dict(date=parsed[0]['date'],vol_pcr=a.put_volume/a.call_volume,oi_pcr=a.put_oi/a.call_oi,rel_turn=(a.put_volume/a.call_volume)/(a.put_oi/a.call_oi),pcr50=x.loc['510050','pcr'],pcr300=x.loc['510300','pcr'],oi50=x.loc['510050','oi_pcr'],oi300=x.loc['510300','oi_pcr'],total_volume=a.call_volume+a.put_volume,total_oi=a.call_oi+a.put_oi))
F=pd.DataFrame(agg).sort_values('date');F.date=pd.to_datetime(F.date);F=F.set_index('date');pd.DataFrame(rows).to_csv(O/'source_aggregate.csv',index=False)
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
E=R/'dot_etf_expansion_20270102';src=json.loads((E/'source.json').read_text());file=E/'510300.parquet';s0=next(x for x in src['files'] if Path(x['path']).stem=='510300');assert hashlib.sha256(file.read_bytes()).hexdigest()==s0['lfs']['oid']
T=pq.ParquetFile(file).read(columns=['timestamp','close']).to_pandas();T=T[T.timestamp>='2020-01-01'];ts=pd.DatetimeIndex(T.timestamp);d=ts.normalize().unique();assert (d.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(d)),unit='m')).equals(ts);p0=T.close.to_numpy().reshape(-1,241);act=pd.read_csv(E/'actions_effective.csv',dtype={'code':str});ca=np.zeros(len(d));sp=np.ones(len(d))
for a in act[act.code=='510300'].itertuples():
 if pd.Timestamp(a.effective) in d:
  i=d.get_loc(pd.Timestamp(a.effective));ca[i]=a.cash;sp[i]=a.split
ref=(np.r_[p0[0,-1],p0[:-1,-1]]-ca)/sp;adj=np.cumprod(p0[:,-1]/ref);scale=np.r_[adj[0],adj[:-1]]/ref
D=pd.DataFrame(dict(close=adj,ten=scale*p0[:,30]),index=d);D['r10']=D.close.pct_change(10);D['r3']=D.close.pct_change(3);D['sigma']=np.log(D.close).diff().rolling(20).std();D['r1']=D.close.pct_change();D['dip']=(D.ten/D.close.shift(10)-1)<-.04;D['jump']=(D.ten/D.close.shift(3)-1)>.025
for x in ['dip','jump']:D[x+'_next']=D[x].shift(-1);D[x+'_new']=D[x].shift(-1).where(~D[x],np.nan)
M=D.join(F,how='inner')
for x in ['vol_pcr','oi_pcr','rel_turn','total_volume','total_oi']:
 q=np.log(M[x]);M[x+'_log']=q;M[x+'_5']=q-q.shift(5);mu=q.rolling(60,min_periods=60).mean().shift(1);sig=q.rolling(60,min_periods=60).std().shift(1);M[x+'_z60']=(q-mu)/sig
M['cross_pcr']=np.log(M.pcr300/M.pcr50);M['date']=M.index;M.to_csv(O/'features_daily_local.csv',index=False)
base=['r10','r3','sigma','r1'];opt=['vol_pcr_z60','oi_pcr_z60','rel_turn_z60','vol_pcr_5','oi_pcr_5','total_volume_z60','total_oi_5','cross_pcr']
def fit(X,y):
 mu=X.mean(axis=0);sd=X.std(axis=0);sd[sd<1e-8]=1;X=(X-mu)/sd;X=np.column_stack([np.ones(len(X)),X]);b=np.zeros(X.shape[1]);reg=np.diag(np.r_[0,np.full(X.shape[1]-1,1.)])
 for _ in range(50):
  p=1/(1+np.exp(-np.clip(X@b,-30,30)));w=np.maximum(p*(1-p),1e-5);g=X.T@(y-p)-reg@b;H=(X*w[:,None]).T@X+reg;off=np.linalg.solve(H,g);b+=off
  if abs(off).max()<1e-7:break
 return mu,sd,b
def predict(model,X):
 mu,sd,b=model;x=np.column_stack([np.ones(len(X)),(X-mu)/sd]);return np.clip(1/(1+np.exp(-np.clip(x@b,-30,30))),1e-6,1-1e-6)
def metrics(y,p):
 y=np.asarray(y,float);p=np.asarray(p,float);n1=y.sum();n0=len(y)-n1;r=pd.Series(p).rank(method='average').to_numpy();auc=(r[y==1].sum()-n1*(n1+1)/2)/(n1*n0) if n1>0 and n0>0 else np.nan
 ix=np.argsort(-p);s=y[ix];ap=float((np.cumsum(s)/(np.arange(len(s))+1)*s).sum()/n1) if n1>0 else np.nan
 return dict(n=len(y),events=int(n1),frequency=float(y.mean()),auc=float(auc),ap=ap,brier=float(np.mean((y-p)**2)),logloss=float(-np.mean(y*np.log(p)+(1-y)*np.log(1-p))))
res=[];pred=[]
for target in ['dip_next','jump_next','dip_new','jump_new']:
 m=M[np.isfinite(M[base+opt].to_numpy()).all(1)&M[target].notna()].copy();m[target]=m[target].astype(int)
 for year in range(2022,2027):
  tr=m[m.index.year<year];te=m[m.index.year==year]
  if len(tr)<200 or len(te)<20 or tr[target].nunique()<2:continue
  for name,fields in [('price_only',base),('option_only',opt),('price_plus_option',base+opt)]:
   model=fit(tr[fields].to_numpy(float),tr[target].to_numpy(float));p=predict(model,te[fields].to_numpy(float));res.append(dict(target=target,year=year,model=name,train_days=len(tr),train_events=int(tr[target].sum()),**metrics(te[target],p)))
   pred.extend(dict(date=str(dt.date()),target=target,year=year,model=name,actual=int(y),prediction=float(q)) for dt,y,q in zip(te.index,te[target],p))
P=pd.DataFrame(pred);P.to_csv(O/'out_of_time_predictions_local.csv',index=False);S=pd.DataFrame(res);S.to_csv(O/'yearly_metrics.csv',index=False)
a=[];boot=[]
for (target,name),W in P.groupby(['target','model']):
 a.append(dict(target=target,model=name,**metrics(W.actual,W.prediction)))
for target,W in P.groupby('target'):
 A=W.pivot(index='date',columns='model',values='prediction');y=W.groupby('date').actual.first().reindex(A.index).to_numpy();p=A.price_only.to_numpy();q=A.price_plus_option.to_numpy();delta=-(y*np.log(p)+(1-y)*np.log(1-p))+(y*np.log(q)+(1-y)*np.log(1-q))
 n=len(delta);rng=np.random.default_rng(20270102)
 for block in [20,60]:
  start=rng.integers(0,n,size=(5000,int(np.ceil(n/block))));ix=((start[:,:,None]+np.arange(block))%n).reshape(5000,-1)[:,:n];z=delta[ix].mean(axis=1);boot.append(dict(target=target,block=block,n=n,mean=delta.mean(),p2_5=float(np.quantile(z,.025)),p97_5=float(np.quantile(z,.975)),positive=float((z>0).mean())))
A0=pd.DataFrame(a);A0.to_csv(O/'overall_metrics.csv',index=False);pd.DataFrame(boot).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_dates=len(F),source_rows=len(rows),etf_days=len(D),actual_last=str(D.index[-1].date()),prediction_rows=len(P),method='expanding 2022 onward annual frozen logistic ridge, exact same out-of-time dates, official prior day activity vs actual ETF next 10:00 pulse, no trade'),indent=2));print(A0.to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(boot).to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

