from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
R=Path.cwd();O=R/'research/dot_sector_etf_late_intraday_source_20270102';P=R/'research/dot_sector_etf_actual_daily_source_20270102';B=R/'research/dot_sector_etf_continuous_allocation_20270102'
A=pd.concat([pd.read_csv(P/'daily_raw.csv',dtype={'code':str}),pd.read_csv(B/'benchmark_daily.csv',dtype={'code':str})],ignore_index=True);A=A.set_index(['code','date'])
man=json.loads((O/'source_manifest.json').read_text());rows=[];all0=[];cross=[]
for x in man:
 c=x['code'];s=x['scale'];p=O/'raw'/f'{c}_{s}.json';b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==x['sha256'];Q=pd.DataFrame(json.loads(b));Q['timestamp']=pd.to_datetime(Q.day);Q['date']=Q.timestamp.dt.strftime('%Y-%m-%d');Q['time']=Q.timestamp.dt.strftime('%H:%M:%S')
 for k in ['open','high','low','close','volume','amount']:Q[k]=pd.to_numeric(Q[k],errors='coerce')
 assert Q.timestamp.is_unique and Q.timestamp.is_monotonic_increasing
 expected=[x.strftime('%H:%M:%S') for x in pd.date_range('2026-01-01 09:30','2026-01-01 11:30',freq=f'{s}min')[1:]]+[x.strftime('%H:%M:%S') for x in pd.date_range('2026-01-01 13:00','2026-01-01 15:00',freq=f'{s}min')[1:]]
 for d,T in Q.groupby('date'):
  full=T.time.tolist()==expected
  if not full:rows.append(dict(code=c,scale=s,date=d,bars=len(T),full=False,ohlc=False,volume_rel=np.nan,amount_rel=np.nan,complete_quality=False,reason='partial or irregular timegrid'));continue
  if (c,d) not in A.index:rows.append(dict(code=c,scale=s,date=d,bars=len(T),full=True,ohlc=False,volume_rel=np.nan,amount_rel=np.nan,complete_quality=False,reason='missing independent daily'));continue
  a=A.loc[c,d];o=np.array([T.open.iloc[0],T.high.max(),T.low.min(),T.close.iloc[-1]]);v=np.array([a.open,a.high,a.low,a.close]);ohlc=np.max(abs(o-v))<.00005
  vol=float(T.volume.sum());amt=float(T.amount.sum());verr=abs(vol/(a.volume_lot*100)-1);aerr=abs(amt/a.amount-1);logic=(T.low<=T[['open','close']].min(axis=1)).all() and (T.high>=T[['open','close']].max(axis=1)).all() and (T.volume>=0).all() and (T.amount>=0).all();good=bool(ohlc and verr<=.01 and aerr<=.01 and logic)
  rows.append(dict(code=c,scale=s,date=d,bars=len(T),full=True,ohlc=bool(ohlc),open_diff=o[0]-v[0],high_diff=o[1]-v[1],low_diff=o[2]-v[2],close_diff=o[3]-v[3],volume_rel=verr,amount_rel=aerr,complete_quality=good,reason='ok' if good else 'cross-source mismatch'))
  T=T.copy();T['code']=c;T['scale']=s;T['quality']=good;all0.append(T)
X=pd.concat(all0,ignore_index=True);W=pd.DataFrame(rows);W.to_csv(O/'daily_audit.csv',index=False);X[['code','scale','date','time','open','high','low','close','volume','amount','quality']].to_csv(O/'intraday.csv',index=False)
for c,T in X.groupby('code'):
 A5=T[(T.scale==5)&T.quality].set_index('timestamp');A15=T[(T.scale==15)&T.quality];g=A5.groupby('date')
 for d,Y in A15.groupby('date'):
  if d not in g.groups:continue
  Z=g.get_group(d)
  for j,a in enumerate(Y.itertuples()):
   P=Z.iloc[j*3:j*3+3];assert P.index[-1]==a.timestamp
   o=np.array([P.open.iloc[0],P.high.max(),P.low.min(),P.close.iloc[-1]]);v=np.array([a.open,a.high,a.low,a.close]);cross.append(dict(code=c,date=d,minute=a.time,ohlc_exact=np.max(abs(o-v))<.00005,volume_relative=abs(P.volume.sum()/a.volume-1) if a.volume>0 else 0.,amount_relative=abs(P.amount.sum()/a.amount-1) if a.amount>0 else 0.))
K=pd.DataFrame(cross);K.to_csv(O/'cross_resolution.csv',index=False);summary=W.groupby(['code','scale']).agg(rows=('bars','sum'),full_days=('full','sum'),exact_ohlc=('ohlc','sum'),quality_days=('complete_quality','sum'),max_volume_relative=('volume_rel','max'),max_amount_relative=('amount_rel','max')).reset_index();summary.to_csv(O/'quality_summary.csv',index=False);(O/'audit_result.json').write_text(json.dumps(dict(files=len(man),days=len(W),full_days=int(W.full.sum()),quality_days=int(W.complete_quality.sum()),cross_bars=len(K),cross_ohlc_exact=int(K.ohlc_exact.sum()) if len(K) else 0),indent=2));print(summary.to_string(index=False));print('cross',len(K),K.ohlc_exact.sum() if len(K) else 0,flush=True)
