from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_5m_native_stock_gap_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
target=[x['date'] for x in json.loads((U/'source_manifest.json').read_text()) if x['date']>='2026-08-07'];assert len(target)==99
members=pd.read_csv(R/'v157/members.csv',dtype=str).original.dropna().tolist();assert len(members)==105 and len(set(members))==105
codes=[('sh.' if c.startswith('6') else 'sz.')+c for c in members]
# Use actual daily-source authoritative status to require all traded days and explicitly classify suspended.
A=np.load(U/'official_daily_safe.npz',allow_pickle=False);ci={c:k for k,c in enumerate(A['codes'])};di={d:k for k,d in enumerate(A['dates'])};trade=A['trade']
protocol=dict(scope='only original 105-stock frozen pool, 99 actual trading sessions 2026-08-07 through 12-31, real raw BaoStock 5m, 63 day maximum requests, one 1.5s minimum pause after each, previous source sample reused. Verify actual daily traded coverage, allow zero rows for actual suspended days and do not make up bars; no 1m reconstruction.',symbols=codes,documentation='https://www.baostock.com/mainContent?file=stockKData.md')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
fields='date,time,code,open,high,low,close,volume,amount,adjustflag';out=[];errors=[];lg=bs.login();assert lg.error_code=='0'
try:
 for j,c in enumerate(codes):
  assert c in ci;seen=set();files=[]
  if c=='sh.600519':
   P=R/'dot_baostock_5m_gap_probe_20270102'
   for z in json.loads((P/'source_manifest.json').read_text()):
    if z['code']!=c or not z['rows']:continue
    f=P/'raw'/z['file'];assert hashlib.sha256(f.read_bytes()).hexdigest()==z['sha'];D=pd.read_csv(f,dtype={'code':str,'time':str});D=D[D.date.isin(target)]
    if len(D):seen.update(D.date);files.append(D);out.append(dict(code=c,start=D.date.min(),end=D.date.max(),rows=len(D),source='verified_probe_cache',path=str(f.relative_to(R)).replace('\\','/'),sha=z['sha']))
  chunks=[];chunk=[]
  for d in target:
   if d in seen:
    if chunk:chunks.append(chunk);chunk=[]
   else:
    chunk.append(d)
    if len(chunk)==63:chunks.append(chunk);chunk=[]
  if chunk:chunks.append(chunk)
  for chunk in chunks:
   a,b=chunk[0],chunk[-1];f=raw/(c+'_'+a+'.csv')
   if f.exists():D=pd.read_csv(f,dtype={'code':str,'time':str})
   else:
    q=bs.query_history_k_data_plus(c,fields,start_date=a,end_date=b,frequency='5',adjustflag='3');rows=[]
    while q.error_code=='0' and q.next():rows.append(q.get_row_data())
    if q.error_code!='0':errors.append(dict(code=c,start=a,end=b,error=q.error_code,message=q.error_msg));raise RuntimeError(errors[-1])
    D=pd.DataFrame(rows,columns=q.fields if len(q.fields) else fields.split(','));D.to_csv(f,index=False);time.sleep(1.5)
   un=set(D.date)-set(chunk);actual={d for d in chunk if trade[di[d],ci[c]]==1}
   missing=actual-set(D.date);bad=D.groupby('date').size();bad=bad[bad!=48]
   if un or missing or len(bad):errors.append(dict(code=c,start=a,end=b,unasked=sorted(un),missing_actual=sorted(missing),bad_grid=bad.to_dict()))
   files.append(D);seen.update(D.date);out.append(dict(code=c,start=a,end=b,rows=len(D),source='actual',path=str(f.relative_to(R)).replace('\\','/'),sha=hashlib.sha256(f.read_bytes()).hexdigest()));(O/'manifest_partial.json').write_text(json.dumps(out,indent=2));(O/'errors_partial.json').write_text(json.dumps(errors,indent=2))
  Q=pd.concat(files).sort_values(['date','time']);assert not Q.duplicated(['date','time']).any();Q.to_csv(O/(c+'_local.csv'),index=False)
  if (j+1)%10==0:print('5m native stocks',j+1,len(codes),'source files',len(out),'errors',len(errors),flush=True)
finally:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(out,indent=2));(O/'errors.json').write_text(json.dumps(errors,indent=2));(O/'result.json').write_text(json.dumps(dict(codes=len(codes),days=len(target),source_files=len(out),rows=sum(x['rows'] for x in out),errors=len(errors),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print('complete',len(codes),len(errors),flush=True)

