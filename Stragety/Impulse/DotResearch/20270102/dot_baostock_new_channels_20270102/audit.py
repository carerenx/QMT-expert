from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_new_channels_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((O/'source_manifest.json').read_text());assert all('sha256' in q for q in meta)
for q in meta:
 p=O/(q['query']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==q['sha256']
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C={c:i for i,c in enumerate(A['codes'])};raw={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
z=(R/'dot_etf_new_time_20270102'/'510300_tx.json').read_text(encoding='utf8');q=json.loads(z[z.index('{'):].rstrip(';\r\n '))['data']['sh510300']['day'];EF=pd.DataFrame([[x[0],float(x[1]),float(x[3]),float(x[4]),float(x[2]),float(x[5])*100,float(x[8])*1e4] for x in q],columns=['date','open','high','low','close','volume','amount']);EF.date=pd.to_datetime(EF.date);EF=EF.set_index('date')
loc={}
for f in ['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data']:
 q=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update({c:R/f/(c+'.pq') for c in q.loc[q.accepted,'code'] if c!='510300'})
loc['510300']=R/'v64/data/510300.pq';expected=np.r_[np.arange(575,691,5),np.arange(785,901,5)];rows=[];minrows=[];coverage=[]
for e in meta:
 if not e['query'].startswith('five_min_'):continue
 c=e['query'][9:];Q=pd.read_csv(O/(e['query']+'.csv'),dtype={'code':str,'time':str});Q['timestamp']=pd.to_datetime(Q.time.str[:14],format='%Y%m%d%H%M%S');Q['date']=Q.timestamp.dt.normalize();assert not Q.timestamp.duplicated().any() and Q.timestamp.is_monotonic_increasing
 tick=.001 if c=='sh.510300' else .01;days=0
 for date,g in Q.groupby('date'):
  t=(g.timestamp.dt.hour*60+g.timestamp.dt.minute).to_numpy()
  if len(t)!=48 or not np.array_equal(t,expected):continue
  days+=1;j=D.get_loc(date)
  if c=='sh.510300':
   row=EF.loc[date];ref=np.array([row.open,row.high,row.low,row.close]);vol0=row.volume;am0=row.amount
  else:
   k=C[c];ref=np.array([raw[x][j,k] for x in ['open','high','low','close']]);vol0=raw['vol_raw'][j,k]*(100 if raw['units'][j,k]==2 else 1);am0=raw['amount'][j,k]
  obs=np.array([g.open.iloc[0],g.high.max(),g.low.min(),g.close.iloc[-1]]);diff=abs(obs-ref)/tick
  rows.append(dict(code=c,date=str(date.date()),max_ticks=float(diff.max()),close_ticks=float(diff[-1]),volume_relative=abs(g.volume.sum()/vol0-1) if vol0>0 else np.nan,amount_relative=abs(g.amount.sum()/am0-1) if am0>0 else np.nan))
 if c[3:] in loc:
  T=pq.read_table(loc[c[3:]],columns=['timestamp','close']).to_pandas();A0=Q.merge(T,on='timestamp',suffixes=('_5','_1'),how='inner')
  for x in A0.itertuples():
   diff=abs(x.close_5-x.close_1)/tick;minrows.append(dict(code=c,date=str(x.date.date()),time=x.timestamp.strftime('%H:%M'),ticks=diff,match=diff<.05))
 coverage.append(dict(code=c,rows=len(Q),full_days=days,first=str(Q.date.min().date()),last=str(Q.date.max().date())))
P=pd.DataFrame(rows);P.to_csv(O/'five_daily_comparison.csv',index=False);M=pd.DataFrame(minrows);M.to_csv(O/'five_minute_comparison.csv',index=False)
a=P.groupby('code').agg(days=('max_ticks','size'),exact_daily=('max_ticks',lambda x:int((x<.05).sum())),within1tick=('max_ticks',lambda x:int((x<=1.05).sum())),exact_close=('close_ticks',lambda x:int((x<.05).sum())),within1pct_volume=('volume_relative',lambda x:int((x<=.01).sum())),within1pct_amount=('amount_relative',lambda x:int((x<=.01).sum())),max_ticks=('max_ticks','max')).reset_index();a.to_csv(O/'daily_audit.csv',index=False)
b=M.groupby('code').agg(bars=('ticks','size'),exact=('match','sum'),within1tick=('ticks',lambda x:int((x<=1.05).sum())),max_ticks=('ticks','max')).reset_index();b.to_csv(O/'minute_audit.csv',index=False)
m=M[M.time=='10:00'].groupby('code').agg(bars=('ticks','size'),exact=('match','sum'),within1tick=('ticks',lambda x:int((x<=1.05).sum())),max_ticks=('ticks','max')).reset_index();m.to_csv(O/'ten_audit.csv',index=False);pd.DataFrame(coverage).to_csv(O/'five_coverage.csv',index=False)
X={}
for dd in ['2020-12-31','2026-12-31']:
 for k in ['industry','hs300','zz500']:
  q=pd.read_csv(O/f'{k}_{dd}.csv',dtype={'code':str});assert not q.code.duplicated().any() and (q.updateDate<=dd).all()
  if k=='hs300':assert len(q)==300
  if k=='zz500':assert len(q)==500
  X[k,dd]=q
 assert not set(X['hs300',dd].code)&set(X['zz500',dd].code)
s={}
for k in ['industry','hs300','zz500']:
 a0=X[k,'2020-12-31'];b0=X[k,'2026-12-31'];s[k]=dict(old=len(a0),new=len(b0),common=len(set(a0.code)&set(b0.code)),date_old=a0.updateDate.unique().tolist(),date_new=b0.updateDate.unique().tolist())
 if k=='industry':
  J=a0.merge(b0,on='code',suffixes=('_old','_new'));s[k]['changed_class']=int((J.industry_old!=J.industry_new).sum())
(O/'membership_audit.json').write_text(json.dumps(s,indent=2,ensure_ascii=False),encoding='utf8');print(a.to_string(index=False));print(b.to_string(index=False));print(m.to_string(index=False));print(s)
