from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sina_15m_source_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
manifest=json.loads((O/'source_manifest.json').read_text())
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C={c:i for i,c in enumerate(A['codes'])};raw={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
folders=['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data'];loc={}
for f in folders:
 au=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update({c:R/f for c in au.loc[au.accepted,'code'] if c!='510300'})
loc['510300']=R/'v64/data'
day=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date)
expected_times=['09:45:00','10:00:00','10:15:00','10:30:00','10:45:00','11:00:00','11:15:00','11:30:00','13:15:00','13:30:00','13:45:00','14:00:00','14:15:00','14:30:00','14:45:00','15:00:00']
rows=[];minute=[];status=[]
for e in manifest:
 c=e['code'];z=json.loads((O/'raw'/(c+'.json')).read_text());b=z['body'].encode();assert hashlib.sha256(b).hexdigest()==e['sha256'];Q=pd.DataFrame(json.loads(b));Q['time']=pd.to_datetime(Q.day);Q['date']=Q.time.dt.normalize()
 for k in ['open','high','low','close','volume','amount']:Q[k]=pd.to_numeric(Q[k],errors='coerce')
 assert not Q.time.duplicated().any() and Q.time.is_monotonic_increasing
 groups={date:g for date,g in Q.groupby('date') if len(g)==16 and list(g.time.dt.strftime('%H:%M:%S'))==expected_times}
 tick=.001 if c=='sh510300' else .01
 if c[2:] in loc:
  path=loc[c[2:]]/(c[2:]+'.pq');T=pq.ParquetFile(path).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T['date']=T.timestamp.dt.normalize()
  for date,g in groups.items():
   if date not in day:continue
   x=T[T.date==date];assert len(x)==241
   # Exact bar close times are not reconstructed: compare the same observed end minute.
   ts=x.set_index('timestamp')
   for a in g.itertuples():
    end=ts.loc[a.time];dr=abs(a.close-float(end.close))/tick
    minute.append(dict(code=c,date=str(date.date()),time=a.time.strftime('%H:%M'),close_ticks=dr,match=dr<.05))
  del T
 for date,g in groups.items():
  j=D.get_loc(date);q0=g.iloc[0];q1=g.iloc[-1];OHL=np.array([q0.open,g.high.max(),g.low.min(),q1.close])
  if c[:2]+'.'+c[2:] in C:
   k=C[c[:2]+'.'+c[2:]];ok=bool(raw['valid'][j,k])
   ref=np.array([raw[x][j,k] for x in ['open','high','low','close']]);dv=raw['vol_raw'][j,k]*(100 if raw['units'][j,k]==2 else 1)
   da=float(raw['amount'][j,k]);V=g.volume.sum();AM=g.amount.sum()
   diff=np.abs(OHL-ref)/tick;rows.append(dict(code=c,date=str(date.date()),valid=ok,open_ticks=diff[0],high_ticks=diff[1],low_ticks=diff[2],close_ticks=diff[3],volume_relative=abs(V/dv-1) if dv>0 else np.nan,amount_relative=abs(AM/da-1) if da>0 else np.nan,ohlc_exact=bool(np.max(diff)<.05)))
  else:
   # ETF official true daily and minute marks were independently checked previously.
   pass
 status.append(dict(code=c,raw_rows=len(Q),full_days=len(groups),first=str(min(groups).date()),last=str(max(groups).date()),minute_source=c[2:] in loc))
P=pd.DataFrame(rows);P.to_csv(O/'daily_comparison.csv',index=False);M=pd.DataFrame(minute);M.to_csv(O/'minute_comparison.csv',index=False)
a=P.groupby('code').agg(days=('valid','size'),exact_daily=('ohlc_exact','sum'),close_exact=('close_ticks',lambda x:int((x<.05).sum())),max_open=('open_ticks','max'),max_high=('high_ticks','max'),max_low=('low_ticks','max'),max_close=('close_ticks','max'),median_volume_rel=('volume_relative','median'),within1pct_volume=('volume_relative',lambda x:int((x<=.01).sum())),within1pct_amount=('amount_relative',lambda x:int((x<=.01).sum()))).reset_index();a.to_csv(O/'daily_audit.csv',index=False)
b=M.groupby('code').agg(bars=('match','size'),exact=('match','sum'),max_ticks=('close_ticks','max'),within1tick=('close_ticks',lambda x:int((x<=1.05).sum()))).reset_index();b.to_csv(O/'minute_audit.csv',index=False);pd.DataFrame(status).to_csv(O/'coverage.csv',index=False)
print(a.to_string(index=False));print(b.to_string(index=False))
