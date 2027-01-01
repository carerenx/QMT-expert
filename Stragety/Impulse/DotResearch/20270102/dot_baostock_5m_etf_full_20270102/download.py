from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_5m_etf_full_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';P=R/'dot_baostock_5m_gap_probe_20270102'
dates=[x['date'] for x in json.loads((U/'source_manifest.json').read_text())];assert len(dates)==1697
protocol=dict(scope='true public raw 5-minute source for 510300 2026-07-06 onward and six other equity ETFs 2026-08-07 onward; 2020 first-quarter query explicitly returned no rows, no retry, prioritize verified recent coverage; non-overlapping requests at most 63 trading sessions each, reuse verified probe dates, 1.5s rate; no fabrication of 1-minute quote or fill. Public provider documented 5m API.',symbols=['sh.510300','sh.510050','sh.510210','sh.510500','sh.588000','sz.159845','sz.159915'],documentation='https://www.baostock.com/mainContent?file=stockKData.md')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
fields='date,time,code,open,high,low,close,volume,amount,adjustflag';out=[];allq={};lg=bs.login();assert lg.error_code=='0'
try:
 for c in protocol['symbols']:
  target=[d for d in dates if d>=('2026-07-06' if c=='sh.510300' else '2026-08-07')];seen=set();files=[]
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
    assert q.error_code=='0' and len(rows)>0,(c,a,b,q.error_code,q.error_msg,len(rows));D=pd.DataFrame(rows,columns=q.fields);D.to_csv(f,index=False);time.sleep(1.5)
   assert set(D.date)==set(chunk) and D.groupby('date').size().eq(48).all(),(c,a,b,D.date.nunique(),set(chunk)-set(D.date))
   files.append(D);seen.update(D.date);out.append(dict(code=c,start=a,end=b,rows=len(D),source='actual',path=str(f.relative_to(R)).replace('\\','/'),sha=hashlib.sha256(f.read_bytes()).hexdigest()));(O/'manifest_partial.json').write_text(json.dumps(out,indent=2));print(c,a,b,'rows',len(D),'known',len(seen),'of',len(target),flush=True)
  Q=pd.concat(files).sort_values(['date','time']);assert not Q.duplicated(['date','time']).any() and Q.groupby('date').size().eq(48).all() and list(Q.date.drop_duplicates())==target
  Q.to_csv(O/(c+'_local.csv'),index=False);allq[c]=len(Q)
finally:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(out,indent=2));(O/'result.json').write_text(json.dumps(dict(rows=allq,total=sum(allq.values()),source_files=len(out),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print('done',allq,flush=True)

