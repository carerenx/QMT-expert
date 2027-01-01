from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_option_risk_late_validation_20270102';O.mkdir(exist_ok=True);S=R/'dot_option_risk_forecast_20270102';src=S/'study.py';ns={'np':np,'pd':pd};exec(compile(src.read_text(encoding='utf8').split('def fit(X,y):')[1].split('res=[];pred=[]')[0].join(['def fit(X,y):','']),'pure_fit','exec'),ns)
# Only previously verified ETF series and exact late 10:00 rows; retain missing days as missing.
old=pd.read_csv(S/'features_daily_local.csv',parse_dates=['date']).set_index('date');old.index=pd.DatetimeIndex(old.index);n={};q=R/'dot_etf_new_time_20270102/study.py';exec(compile(q.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf_daily','exec'),n);F=n['F']['510300'];D=pd.DataFrame(index=F.index);D['close']=F.adj;D['r10']=D.close.pct_change(10);D['r3']=D.close.pct_change(3);D['sigma']=np.log(D.close).diff().rolling(20).std();D['r1']=D.close.pct_change();D['ten']=old.ten.reindex(D.index)
A=pd.read_csv(R/'dot_ths_minute_probe_20270102/new_etf_trigger_audit.csv',parse_dates=['date']).set_index('date');assert len(A)==53;D.loc[A.index,'ten']=A.price10*F.adj.reindex(A.index)/F.close.reindex(A.index) # scale within same trading day
for x,shift,thr,direction in [('dip',10,-.04,-1),('jump',3,.025,1)]:
 ret=D.ten/D.close.shift(shift)-1;D[x]=np.where(ret.notna(),(direction*ret>direction*thr).astype(float),np.nan)
 if x=='dip':assert (D.loc[A.index,x]==(A.r10<-.04).astype(float)).all()
 else:assert (D.loc[A.index,x]==(A.r3>.025).astype(float)).all()
 D[x+'_next']=D[x].shift(-1);D[x+'_new']=D[x].shift(-1).where(D[x]==0)
D['label_date']=D.index.to_series().shift(-1)
# Obtain full official option aggregates including daily source after prior minute archive.
P=pd.read_csv(S/'source_aggregate.csv',dtype={'code':str},parse_dates=['date']);P=P[P.code.isin(['510050','510300'])]
G=P.groupby('date')[['call_volume','put_volume','call_oi','put_oi']].sum();H=P.pivot(index='date',columns='code',values='pcr');J=P.pivot(index='date',columns='code',values='oi_pcr');G['vol_pcr']=G.put_volume/G.call_volume;G['oi_pcr']=G.put_oi/G.call_oi;G['rel_turn']=G.vol_pcr/G.oi_pcr;G['total_volume']=G.call_volume+G.put_volume;G['total_oi']=G.call_oi+G.put_oi;G['cross_pcr']=np.log(H['510300']/H['510050']);D=D.join(G,how='left')
for x in ['vol_pcr','oi_pcr','rel_turn','total_volume','total_oi']:
 z=np.log(D[x]);D[x+'_5']=z-z.shift(5);D[x+'_z60']=(z-z.rolling(60,min_periods=60).mean().shift(1))/z.rolling(60,min_periods=60).std().shift(1)
base=['r10','r3','sigma','r1'];opt=['vol_pcr_z60','oi_pcr_z60','rel_turn_z60','vol_pcr_5','oi_pcr_5','total_volume_z60','total_oi_5','cross_pcr']
res=[];pred=[]
for target in ['dip_next','jump_next','dip_new','jump_new']:
 m=D[np.isfinite(D[base+opt].to_numpy()).all(1)&D[target].notna()]
 for year in range(2022,2027):
  tr=m[(m.index.year<year)&(m.label_date<pd.Timestamp(str(year)+'-01-01'))];te=m[m.index.year==year]
  for name,fields in [('price_only',base),('option_only',opt),('price_plus_option',base+opt)]:
   model=ns['fit'](tr[fields].to_numpy(float),tr[target].to_numpy(float));p=ns['predict'](model,te[fields].to_numpy(float))
   for date,y,p0,ld in zip(te.index,te[target],p,te.label_date):
    pred.append(dict(date=str(date.date()),label_date=str(ld.date()),period='late_independent' if ld>=A.index[0] else 'old',year=year,target=target,model=name,actual=int(y),prediction=float(p0)))
Q=pd.DataFrame(pred);Q.to_csv(O/'predictions_local.csv',index=False)
for (t,per,n),w in Q.groupby(['target','period','model']):res.append(dict(target=t,period=per,model=n,**ns['metrics'](w.actual,w.prediction)))
Z=pd.DataFrame(res);Z.to_csv(O/'summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(late_actual_10am_dates=len(A),predictions=len(Q),method='fully observed daily ETF, exact old and new actual 10:00 only; next-day labels never bridge missing minute gap; annual frozen model excludes labels crossing year boundary',actual_late_days=int(Q[Q.period=='late_independent'].label_date.nunique()),source_sha=hashlib.sha256((S/'source_aggregate.csv').read_bytes()).hexdigest()),indent=2))
print(Z[Z.period=='late_independent'].round(4).to_string(index=False),flush=True)

