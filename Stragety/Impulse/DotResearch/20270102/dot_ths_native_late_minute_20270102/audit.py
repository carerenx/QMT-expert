from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_native_late_minute_20270102';man=json.loads((O/'source_manifest.json').read_text());assert len(man)==112
U=np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz');C=list(U['codes']);cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(U['dates']));uidx={x:i for i,x in enumerate(d)};raw={x:U[x] for x in ['open','high','low','close','amount','valid','units','vol_raw']}
ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);F=ns['F'];C0=pd.read_csv(R/'v157'/'members.csv',dtype=str).original.dropna().tolist();codes=['510300']+C0;cd={c:k for k,c in enumerate(codes)}
dd=d[d>=pd.Timestamp('2026-10-20')];assert len(dd)==53;di={x:i for i,x in enumerate(dd)};bars=np.full((len(dd),241,len(codes),6),np.nan);observed=np.zeros((len(dd),len(codes)),bool);out=[];missing=[]
grid=np.r_[570:691,781:901];all_etf=set(['510300','510050','510500','510210','588000','159845','159915'])
for z in man:
 p=O/'raw'/(z['code']+'.json');bb=p.read_bytes();assert hashlib.sha256(bb).hexdigest()==z['sha256'];j=json.loads(bb);L=j.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else [];assert len(v)==z['rows'];c=z['code']
 if not len(v):continue
 Q=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);Q['time']=pd.to_datetime(Q.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);Q['date']=Q.time.dt.normalize()
 for dt,W in Q.groupby('date'):
  x=W[['open','high','low','close','volume','amount']].to_numpy(float);grid_ok=len(W)==241 and np.array_equal(W.time.dt.hour.to_numpy()*60+W.time.dt.minute.to_numpy(),grid)
  if not grid_ok:
   out.append(dict(code=c,date=str(dt.date()),rows=len(W),grid_ok=False,actual_traded=bool(x[:,4].sum()>0),daily_match=False,volume_rel=np.nan,amount_rel=np.nan,invalid_avg=0,scope='etf' if c in all_etf else 'stock'))
   continue
  i=uidx[dt];actual_traded=x[:,4].sum()>0;OH=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);scope='etf' if c in all_etf else 'stock'
  if c in all_etf:
   b=F[c].loc[dt];a0=np.array([b.open,b.high,b.low,b.close]);mv=float(b.volume);ma=float(b.amount);actual_valid=mv>0;tol=.00051
  else:
   sym=('sh.' if c.startswith('6') else 'sz.')+c;k=cm[sym];a0=np.array([raw[n][i,k] for n in ['open','high','low','close']]);mv=float(raw['vol_raw'][i,k])*(100 if raw['units'][i,k]==2 else 1);ma=float(raw['amount'][i,k]);actual_valid=bool(raw['valid'][i,k]);tol=.0051
  match=bool(actual_valid and actual_traded and np.max(abs(OH-a0))<tol)
  volrel=abs(x[:,4].sum()/mv-1) if actual_valid and mv>0 else np.nan;amtrel=abs(x[:,5].sum()/ma-1) if actual_valid and ma>0 else np.nan
  q=x[:,4]>0;avg=x[q,5]/x[q,4];bad=int(((avg<x[q,2]-.011)|(avg>x[q,1]+.011)).sum());out.append(dict(code=c,date=str(dt.date()),rows=len(x),grid_ok=grid_ok,actual_traded=bool(actual_traded),daily_valid=actual_valid,daily_match=match,volume_rel=volrel,amount_rel=amtrel,invalid_avg=bad,scope=scope))
  if c in cd and dt in di:
   i0=di[dt];k0=cd[c];assert not observed[i0,k0];bars[i0,:,k0,:]=x;observed[i0,k0]=True
for j,dt in enumerate(dd):
 for k,c in enumerate(codes):
  if observed[j,k]:continue
  actual_valid=True if c=='510300' else bool(raw['valid'][uidx[dt],cm[('sh.' if c.startswith('6') else 'sz.')+c]])
  missing.append(dict(code=c,date=str(dt.date()),daily_actual_traded=actual_valid))
P=pd.DataFrame(out);P.to_csv(O/'daily_audit_local.csv',index=False);M=pd.DataFrame(missing);M.to_csv(O/'missing_local.csv',index=False)
S=[]
for scope,W in [('all',P)]+list(P.groupby('scope')):
 for per,V in [('all',W),('late_round',W[W.date>='2026-11-13'])]:
  S.append(dict(scope=scope,period=per,stock_days=len(V),grid_ok=int(V.grid_ok.sum()),traded=int(V.actual_traded.sum()),daily_match=int(V.daily_match.sum()),volume_within1pct=int((V.volume_rel<=.01).sum()),amount_within1pct=int((V.amount_rel<=.01).sum()),invalid_avg=int(V.invalid_avg.sum())))
pd.DataFrame(S).to_csv(O/'audit_summary.csv',index=False)
D=pd.DataFrame(dict(date=dd.strftime('%Y-%m-%d'),observed=observed.sum(1),missing=(~observed).sum(1)));D.to_csv(O/'native_coverage.csv',index=False);np.savez_compressed(O/'native_bars.npz',codes=np.array(codes),dates=np.array(dd.strftime('%Y-%m-%d'),dtype='U10'),bars=bars,observed=observed)
res=dict(files=len(man),source_rows=sum(z['rows'] for z in man),source_days=len(P),native_days=len(dd),native_expected=len(dd)*len(codes),native_observed=int(observed.sum()),native_late_expected=int((dd>=pd.Timestamp('2026-11-13')).sum())*len(codes),native_late_observed=int(observed[dd>=pd.Timestamp('2026-11-13')].sum()),missing_traded=int(M.daily_actual_traded.sum()) if len(M) else 0,late_missing_traded=int(M.loc[M.date>='2026-11-13','daily_actual_traded'].sum()) if len(M) else 0,sha=hashlib.sha256((O/'native_bars.npz').read_bytes()).hexdigest())
(O/'result.json').write_text(json.dumps(res,indent=2));print(pd.DataFrame(S).to_string(index=False));print(res);print(D[D.missing>0].to_string(index=False),flush=True)

