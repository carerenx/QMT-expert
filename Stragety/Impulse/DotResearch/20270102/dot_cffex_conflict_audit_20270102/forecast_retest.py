from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_conflict_audit_20270102';O.mkdir(exist_ok=True)
A=R/'dot_cffex_market_features_20270102';B=R/'dot_cffex_skew_term_20270102';C=R/'dot_option_risk_forecast_20270102';F=pd.read_csv(O/'features_quarantined.csv');F.date=pd.to_datetime(F.date);F=F.set_index('date');K=pd.read_csv(O/'skew_quarantined.csv');K.date=pd.to_datetime(K.date);K=K.set_index('date')
# Actual daily ETF close includes publicly verified corporate adjustments, late 2026 daily data only.
ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=ns['F']['510300'];D=pd.DataFrame(index=E.index);r=np.log(E.adj).diff();D['return']=r;D['rv5']=r.pow(2).rolling(5).mean()*242;D['rv20']=r.pow(2).rolling(20).mean()*242;D['rv60']=r.pow(2).rolling(60).mean()*242
target=[];last=[]
for i,t in enumerate(D.index):
 end=t+pd.Timedelta(days=30);j=D.index.searchsorted(end,side='right')
 if end>D.index[-1] or j-i-1<10:target.append(np.nan);last.append(pd.NaT);continue
 target.append(float(r.iloc[i+1:j].pow(2).sum())*365/30);last.append(D.index[j-1])
D['target']=target;D['label_end']=last
D=D.join(F[['IO_settle_0.02_atm30','IO_close_0.02_atm30','IO_settle_0.02_variance30','IF_basis30','IC_basis30','IF_slope_annual']]).join(K[['settle_skew30','settle_inversion']])
# Use independently audited actual option activity; if the 10:00 forecast reader hasn't joined December daily, parse official daily source directly.
U=R/'dot_sse_option_daily_20270102';man=json.loads((U/'source_manifest.json').read_text());rows=[]
for z in man:
 p=U/'raw'/(z['date']+'.json');b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==z['sha256'];t=b.decode('utf8');q=json.loads(t[t.index('{'):t.rindex('}')+1])['result'];x=[x for x in q if x['SECURITY_CODE'] in ['510050','510300']];assert len(x)==2
 def s(f):return sum(float(a[f].replace(',','')) for a in x)
 pcr=s('PUT_VOLUME')/s('CALL_VOLUME');oi=s('LEAVES_PUT_QTY')/s('LEAVES_CALL_QTY');rows.append(dict(date=pd.Timestamp(z['date']),sse_pcr=pcr,sse_rel_turn=pcr/oi))
Q=pd.DataFrame(rows).set_index('date').sort_index();D=D.join(Q)
D['iv']=D['IO_settle_0.02_atm30']**2;D['iv_close']=D['IO_close_0.02_atm30']**2;D['iv_restricted']=D['IO_settle_0.02_variance30']**2
for k in ['rv5','rv20','rv60','iv','iv_close','iv_restricted','sse_pcr','sse_rel_turn']:D['log_'+k]=np.log(np.maximum(D[k],1e-10))
D['basis_gap']=D.IC_basis30-D.IF_basis30
base=['log_rv5','log_rv20','log_rv60'];iv=['log_iv'];risk=['settle_skew30','settle_inversion','IF_basis30','basis_gap','IF_slope_annual'];activity=['log_sse_pcr','log_sse_rel_turn']
D=D[np.isfinite(D[base+iv+risk+activity+['target','iv_close','iv_restricted']].to_numpy()).all(1)&(D.target>0)].copy()
def train_predict(tr,te,fields):
 X=tr[fields].to_numpy(float);Y=np.log(tr.target.to_numpy());mu=X.mean(0);sd=X.std(0);sd[sd<1e-8]=1;X=np.column_stack([np.ones(len(X)),(X-mu)/sd]);reg=np.diag(np.r_[0,np.ones(X.shape[1]-1)]);b=np.linalg.solve(X.T@X+reg,X.T@Y);z=np.column_stack([np.ones(len(te)),(te[fields].to_numpy(float)-mu)/sd]);return np.exp(np.clip(z@b,-14,4))
def metric(y,p):
 y=np.asarray(y,float);p=np.maximum(np.asarray(p,float),1e-10);ratio=y/p;qlike=ratio-np.log(ratio)-1;return dict(n=len(y),qlike=float(qlike.mean()),log_mse=float(np.mean((np.log(y)-np.log(p))**2)),iv_mae=float(np.mean(abs(np.sqrt(y)-np.sqrt(p)))),corr=float(pd.Series(np.sqrt(y)).corr(pd.Series(np.sqrt(p)))),mean_forecast=float(np.sqrt(p).mean()),mean_realized=float(np.sqrt(y).mean()))
pred=[];met=[]
for year in range(2022,2027):
 cutoff=pd.Timestamp(f'{year}-01-01');tr=D[(D.index<cutoff)&(D.label_end<cutoff)];te=D[D.index.year==year]
 if len(tr)<150 or len(te)<20:continue
 forecasts={'trailing20':te.rv20.to_numpy(),'actual_iv_settle':te.iv.to_numpy(),'actual_iv_close':te.iv_close.to_numpy(),'listed_variance':te.iv_restricted.to_numpy(),'har_price':train_predict(tr,te,base),'har_plus_iv':train_predict(tr,te,base+iv),'har_plus_risk':train_predict(tr,te,base+iv+risk),'har_plus_activity':train_predict(tr,te,base+iv+risk+activity)}
 for name,p in forecasts.items():
  y=te.target.to_numpy();met.append(dict(year=year,model=name,train=len(tr),**metric(y,p)));pred.extend(dict(date=str(dt.date()),year=year,model=name,actual=float(a),prediction=float(b)) for dt,a,b in zip(te.index,y,p))
P=pd.DataFrame(pred);P.to_csv(O/'predictions_local.csv',index=False);pd.DataFrame(met).to_csv(O/'yearly.csv',index=False);S=[]
for name,W in P.groupby('model'):S.append(dict(model=name,**metric(W.actual,W.prediction)))
pd.DataFrame(S).to_csv(O/'overall.csv',index=False);A=P.pivot(index='date',columns='model',values='prediction');y=P.groupby('date').actual.first().reindex(A.index).to_numpy();a=A.har_price.to_numpy();base_qlike=y/a-np.log(y/a)-1;out=[]
for key in A:
 if key=='har_price':continue
 p=A[key].to_numpy();delta=base_qlike-(y/p-np.log(y/p)-1);n=len(delta);rng=np.random.default_rng(20270102)
 for b in [20,60]:
  z=rng.integers(0,n,size=(5000,int(np.ceil(n/b))));ix=((z[:,:,None]+np.arange(b))%n).reshape(5000,-1)[:,:n];v=delta[ix].mean(1);out.append(dict(model=key,block=b,mean=delta.mean(),p2_5=np.quantile(v,.025),p97_5=np.quantile(v,.975),positive=(v>0).mean()))
pd.DataFrame(out).to_csv(O/'paired_blocks.csv',index=False);(O/'result.json').write_text(json.dumps(dict(eligible_days=len(D),first=str(D.index[0].date()),last=str(D.index[-1].date()),prediction_rows=len(P),method='actual next 30 calendar day realized variance; annual expanding regression, label-end embargo, no future labels; QLIKE; common complete dates; no trading'),indent=2));print(pd.DataFrame(S).to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(out).to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

