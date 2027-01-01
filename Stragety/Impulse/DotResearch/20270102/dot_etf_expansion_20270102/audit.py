from pathlib import Path
import sys,json,re,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_expansion_20270102'
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
src=json.loads((O/'source.json').read_text()); actions=json.loads((O/'actions_source.json').read_text())
act=[]; rows=[]; splits=[]; daily=[]; invalid=[]
for x in actions:
 assert 'error' not in x,x
 c=x['code']
 for tab in x['tables']:
  for row in tab[1:]:
   if len(row)==5 and re.fullmatch(r'20[12]\d-\d\d-\d\d',row[2]):
    val=float(re.search(r'现金([\d.]+)元',row[3]).group(1))/10;act.append(dict(code=c,date=row[2],cash=val,split=1.,payment=row[4],source=x['url']))
   elif len(row)==4 and re.fullmatch(r'20[12]\d-\d\d-\d\d',row[1]):
    val=float(row[3].split(':')[-1]);act.append(dict(code=c,date=row[1],cash=0.,split=val,payment=row[1],source=x['url']))
A=pd.DataFrame(act).sort_values(['code','date']);A.to_csv(O/'actions_parsed.csv',index=False)
for x in src['files']:
 c=Path(x['path']).stem;p=O/(c+'.parquet')
 if not p.exists() or p.stat().st_size!=x['size']:continue
 b=p.read_bytes();sha=hashlib.sha256(b).hexdigest()
 if x.get('lfs',{}).get('oid'):assert sha==x['lfs']['oid']
 data=pq.ParquetFile(p).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas()
 assert not data.timestamp.duplicated().any() and data.timestamp.is_monotonic_increasing
 assert ((data.high>=data[['low','open','close']].max(1)-1e-9)&(data.low<=data[['open','close']].min(1)+1e-9)&(data.volume>=0)&(data.turnover>=0)&(data.close>0)).all(),c
 data=data[data.timestamp>='2020-01-01'].copy();data['date']=data.timestamp.dt.normalize();data['minute']=data.timestamp.dt.hour*60+data.timestamp.dt.minute
 N=data.groupby('date').size();complete=N[N==241].index; expected=list(range(570,691))+list(range(781,901))
 bad=[]
 for d,z in data.groupby('date'):
  if len(z)!=241 or z.minute.tolist()!=expected:bad.append(str(d.date()))
 z=data[data.date.isin(complete)&~data.date.astype(str).isin(bad)].pivot(index='date',columns='minute',values='close')
 O0=data[data.date.isin(z.index)].groupby('date').agg(amt=('turnover','sum'),volume=('volume','sum'))
 # Split effective first trading bar with adjusted price ratio; inspect announced date and following 3 observed sessions.
 for a in A[(A.code==c)&(A.split!=1)].itertuples():
  d=pd.Timestamp(a.date)
  if d<z.index[0] or d>z.index[-1]:continue
  ix=z.index.searchsorted(d)
  for i in range(max(1,ix-1),min(len(z),ix+4)):
   splits.append(dict(code=c,announced=a.date,date=str(z.index[i].date()),split=a.split,prevclose=z.iloc[i-1,-1],open=z.iloc[i,0],ratio=z.iloc[i,0]/z.iloc[i-1,-1],adjusted_ratio=z.iloc[i,0]/z.iloc[i-1,-1]*a.split))
 for i in range(1,len(z)):
  rat=z.iloc[i,0]/z.iloc[i-1,-1]
  if rat<.88 or rat>1.12:invalid.append(dict(code=c,date=str(z.index[i].date()),prev=str(z.index[i-1].date()),ratio=rat))
 rows.append(dict(code=c,sha256=sha,rows=len(data),complete=len(z),first=str(z.index[0].date()),last=str(z.index[-1].date()),partial=len(bad),partial_dates=';'.join(bad),median_turnover=O0.amt.median(),zero_volume=int((data.volume==0).sum()),raw_jump_count=int(((z.iloc[:,0]/z.iloc[:,-1].shift(1)<.88)|(z.iloc[:,0]/z.iloc[:,-1].shift(1)>1.12)).sum())))
 # Store daily raw diagnostic only; no adjusted labels until split dates verified.
 for d,r in z.iterrows():daily.append(dict(code=c,date=str(d.date()),open=r.iloc[0],ten=r.iloc[30],entry=r.iloc[41],exit=r.iloc[40],close=r.iloc[-1],volume=O0.loc[d,'volume'],amount=O0.loc[d,'amt']))
 print(c,rows[-1],flush=True)
pd.DataFrame(rows).to_csv(O/'data_audit.csv',index=False);pd.DataFrame(splits).to_csv(O/'split_alignment.csv',index=False);pd.DataFrame(invalid).to_csv(O/'raw_discontinuities.csv',index=False);pd.DataFrame(daily).to_csv(O/'daily_raw.csv',index=False)
print(pd.DataFrame(splits).to_string(index=False),flush=True);print(pd.DataFrame(invalid).to_string(index=False),flush=True)
