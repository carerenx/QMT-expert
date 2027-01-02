from pathlib import Path
import urllib.request,hashlib,json,time
import pandas as pd,numpy as np,pyarrow.parquet as pq
R=Path.cwd();O=R/'research/dot_dynamic_constituent_independent_hf_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102';src=json.loads((D/'dot_etf_expansion_20270102/source.json').read_text());m=next(x for x in src['files'] if x['path'].endswith('/510300.parquet'));u=src['repository']+'/resolve/'+src['revision']+'/'+m['path'];p=O/'510300_hf.parquet'
if not p.exists():
 with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=120) as r:b=r.read()
 assert len(b)==m['size'] and hashlib.sha256(b).hexdigest()==m['lfs']['oid'];p.write_bytes(b)
assert p.stat().st_size==m['size'] and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==m['lfs']['oid']
Q=pq.read_table(p).to_pandas();Q.timestamp=pd.to_datetime(Q.timestamp);Q['date']=Q.timestamp.dt.strftime('%Y-%m-%d');Q['tm']=Q.timestamp.dt.strftime('%H:%M');assert Q.timestamp.is_unique
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});N=N[N.code=='510300'].sort_values('date').set_index('date');dates=N.index.tolist();di={d:i for i,d in enumerate(dates)}
daily=[];ten={}
for d,V in Q.groupby('date'):
 if len(V)!=241 or d not in N.index:continue
 z=N.loc[d];price=V[V.tm=='10:00'];assert len(price)==1
 exact=abs(V.close.iloc[-1]-z.raw_close)<.00051
 if exact:ten[d]=float(price.close.iloc[0])
 daily.append(dict(date=d,raw_close=V.close.iloc[-1],reference_close=z.raw_close,price_close_exact=exact,at10=float(price.close.iloc[0]),rows=len(V)))
A=pd.DataFrame(daily);A.to_csv(O/'etf_clock_daily.csv',index=False)
F=pd.read_csv(O/'frozen_windows.csv').drop_duplicates('date');events=[]
B=[]
for fn in ['dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv']:
 T=pd.read_csv(D/fn);B.append(T)
B=pd.concat(B);known=B.groupby('date').confirmed.first()
for a in F.itertuples():
 j=di[a.date];assert j>=10 and a.date in ten
 e=N.market_adj.to_numpy();cl=N.raw_close.to_numpy();x=e[j]*ten[a.date]/cl[j];dip=x/e[j-10]-1;jump=x/e[j-3]-1;mode='dip' if dip<-.04 else 'jump' if jump>.025 else 'cash';confirm=mode=='dip' and e[j+2]/x>1+1e-12
 events.append(dict(date=a.date,mode_frozen=a.mode,mode_hf=mode,dip=dip,jump=jump,ten_price=ten[a.date],confirm_hf=confirm,confirm_frozen=bool(known.loc[a.date]),mode_match=mode==a.mode,confirm_match=bool(known.loc[a.date])==confirm))
E=pd.DataFrame(events);E.to_csv(O/'etf_clock_frozen_crosscheck.csv',index=False);(O/'etf_clock_result.json').write_text(json.dumps(dict(source_url=u,source_sha=m['lfs']['oid'],complete_days=len(A),exact_daily=int(A.price_close_exact.sum()),events=len(E),mode_match=int(E.mode_match.sum()),confirm_match=int(E.confirm_match.sum())),indent=2));print((O/'etf_clock_result.json').read_text());print(E[~E.mode_match|~E.confirm_match].to_string(index=False),flush=True)
