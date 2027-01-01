from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_index_volatility_calibration_20270102';O.mkdir(exist_ok=True);C=R/'dot_cffex_conflict_audit_20270102';P=R/'dot_cffex_spot_index_source_20270102'
protocol=dict(target='actual underlying CSI300 index, next 30 natural days realized variance annualized 365/30, not ETF; verified source, 2 exchange conflict dates quarantined',models='trail20, actual implied variance, implied variance scaled to past QLIKE-optimal factor, ridge log-HAR price, same HAR past-only QLIKE calibration, same HAR+IV and calibration, fixed 50/50 calibrated combination',calibration='c = mean(actual historical variance / fitted forecast), training only; annual frozen 2022+ with full 30day label embargo; same complete test dates',metrics='QLIKE proper conditional second moment, log MSE, MAE, ROC for realized risk exceeding prior 60-day median; paired 20/60 day blocks')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
S=pd.read_csv(P/'spot_daily.csv',parse_dates=['date'],dtype={'code':str});S=S[S.code=='sh.000300'].set_index('date').sort_index();assert len(S)==1697 and S.index.is_unique;assert abs(S.close.shift(1)-S.preclose).dropna().max()<.011
F=pd.read_csv(C/'features_quarantined.csv',parse_dates=['date']).set_index('date');assert F.index.equals(S.index)
r=np.log(S.close/S.preclose);D=pd.DataFrame(index=S.index)
for w in [5,20,60]:D['rv'+str(w)]=r.pow(2).rolling(w).mean()*242
target=[];last=[]
for i,t in enumerate(D.index):
 end=t+pd.Timedelta(days=30);j=D.index.searchsorted(end,side='right')
 if end>D.index[-1] or j-i-1<10:target.append(np.nan);last.append(pd.NaT);continue
 target.append(float(r.iloc[i+1:j].pow(2).sum())*365/30);last.append(D.index[j-1])
D['target']=target;D['label_end']=last;D['IV']=F['IO_close_0.02_atm30']**2;D['IV_settle']=F['IO_settle_0.02_atm30']**2
D['risk_threshold']=D.rv20.rolling(60,min_periods=60).median().shift(1)
base=['rv5','rv20','rv60'];D=D[np.isfinite(D[base+['target','IV','IV_settle','risk_threshold']].to_numpy()).all(1)&(D.target>0)&(D.IV>0)].copy()
def fit(tr,te,cols):
 X=np.log(tr[cols].to_numpy(float));Y=np.log(tr.target.to_numpy());mu=X.mean(0);sd=X.std(0);sd[sd<1e-8]=1;X=np.column_stack([np.ones(len(X)),(X-mu)/sd]);g=np.diag(np.r_[0.,np.ones(X.shape[1]-1)]);beta=np.linalg.solve(X.T@X+g,X.T@Y);pred=lambda x:np.exp(np.column_stack([np.ones(len(x)),(np.log(x[cols].to_numpy(float))-mu)/sd])@beta);a=pred(tr);b=pred(te);c=float(np.mean(tr.target.to_numpy()/a));return b,b*c,c
def metrics(y,p,thr):
 y=np.asarray(y,float);p=np.asarray(p,float);a=y/p;label=y>thr;r=pd.Series(p/thr).rank(method='average').to_numpy();n1=label.sum();n0=len(y)-n1;auc=(r[label].sum()-n1*(n1+1)/2)/(n1*n0) if n1>0 and n0>0 else np.nan
 return dict(n=len(y),qlike=float(np.mean(a-np.log(a)-1)),log_mse=float(np.mean(np.square(np.log(y)-np.log(p)))),iv_mae=float(np.mean(abs(np.sqrt(y)-np.sqrt(p)))),corr=float(pd.Series(np.sqrt(y)).corr(pd.Series(np.sqrt(p)))),mean_forecast=float(np.sqrt(p).mean()),mean_realized=float(np.sqrt(y).mean()),risk_auc=float(auc))
out=[];pred=[];cal=[]
for year in range(2022,2027):
 cutoff=pd.Timestamp(f'{year}-01-01');tr=D[(D.index<cutoff)&(D.label_end<cutoff)];te=D[D.index.year==year]
 if len(tr)<150 or len(te)<20:continue
 p0,p1,c1=fit(tr,te,base);q0,q1,c2=fit(tr,te,base+['IV']);c3=float(np.mean(tr.target/tr.IV));c4=float(np.mean(tr.target/tr.IV_settle));cal.append(dict(year=year,training_dates=len(tr),har_scale=c1,har_iv_scale=c2,iv_scale=c3,iv_settle_scale=c4,last_label=str(tr.label_end.max().date())))
 fc={'trailing20':te.rv20.to_numpy(),'har_log':p0,'har_calibrated':p1,'har_iv_log':q0,'har_iv_calibrated':q1,'iv_raw':te.IV.to_numpy(),'iv_calibrated':te.IV.to_numpy()*c3,'iv_settle_calibrated':te.IV_settle.to_numpy()*c4,'blend50':.5*p1+.5*te.IV.to_numpy()*c3}
 for name,p in fc.items():
  y=te.target.to_numpy();thr=te.risk_threshold.to_numpy();out.append(dict(period=str(year),model=name,**metrics(y,p,thr)))
  pred.extend(dict(date=str(dt.date()),year=year,model=name,actual=float(a),prediction=float(b),threshold=float(t)) for dt,a,b,t in zip(te.index,y,p,thr))
Q=pd.DataFrame(pred);Q.to_csv(O/'predictions_local.csv',index=False);pd.DataFrame(cal).to_csv(O/'calibration.csv',index=False)
for per,X in [('all',Q),('early',Q[Q.year<=2023]),('recent',Q[(Q.year>=2024)&(Q.date<='2026-08-06')]),('late',Q[Q.date>'2026-08-06'])]:
 for k,W in X.groupby('model'):out.append(dict(period=per,model=k,**metrics(W.actual,W.prediction,W.threshold.to_numpy())))
S0=pd.DataFrame(out);S0.to_csv(O/'summary.csv',index=False);A=Q.pivot(index='date',columns='model',values='prediction');y=Q.groupby('date').actual.first().reindex(A.index).to_numpy();base=A.har_calibrated.to_numpy();bl=y/base-np.log(y/base)-1;B=[]
for k in A:
 if k=='har_calibrated':continue
 p=A[k].to_numpy();delta=bl-(y/p-np.log(y/p)-1);n=len(delta);rng=np.random.default_rng(20270102)
 for b in [20,60]:
  ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/b))))[:,:,None]+np.arange(b))%n).reshape(5000,-1)[:,:n];v=delta[ix].mean(1);B.append(dict(model=k,block=b,n=n,delta=delta.mean(),lo=float(np.quantile(v,.025)),hi=float(np.quantile(v,.975)),positive=float((v>0).mean())))
pd.DataFrame(B).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(actual_index_dates=len(r),common_complete_days=len(D),predicted_dates=Q.date.nunique(),models=Q.model.nunique(),source_sha=hashlib.sha256((P/'spot_daily.csv').read_bytes()).hexdigest(),iv_sha=hashlib.sha256((C/'features_quarantined.csv').read_bytes()).hexdigest()),indent=2));print(S0[S0.period.isin(['all','late'])].round(4).to_string(index=False));print(pd.DataFrame(B).round(4).to_string(index=False),flush=True)

