from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_daily_actual_market_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);U=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');dates=pd.DatetimeIndex(pd.to_datetime(U['dates']));assert len(dates)==1697
# Previous daily sources are reused by verified path; no duplicate network requests.
cache=[R/'dot_external_late_60day_reference_20270102/raw',R/'dot_ths_late_daily_reference_20270102/raw',R/'dot_weekly_actual_market_20270102/raw',R/'dot_baostock_monthly_valuation_20270102/raw',R/'dot_baostock_status_20270102/raw',R/'dot_pulse_actual_breadth_source_20270102/raw',R/'dot_native_jump_breadth_source_20270102/raw']
fields=['date','code','open','high','low','close','preclose','tradestatus','isST','volume','amount','turn']
protocol=dict(scope='all 1697 actual trading dates 2020-2026, public BaoStock daily A-stock market snapshots, one normal request per missing date, reuse previous verified sources if full schema; no invented reference or status',rate='at least 1.5 seconds after each successful new public request; stop on unexpected response, resume from cached valid dates',schema=fields)
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
out=[];lg=False;new=0
# First verify recent independent market source dates, then chronology. Actual date metadata preserved and sorted in final manifest.
order=list(dates[dates>=pd.Timestamp('2026-08-21')])+list(dates[dates<pd.Timestamp('2026-08-21')]);assert len(order)==1697
try:
 for x in order:
  dd=str(x.date());p=raw/(dd+'.csv');source='new'
  if not p.exists():
   for f in cache:
    q=f/p.name
    if q.exists():
     v=pd.read_csv(q,nrows=2)
     if all(k in v for k in fields):
      p=q;source='verified_cache';break
  if not p.exists():
   if not lg:
    z=bs.login();assert z.error_code=='0';lg=True
   z=bs.query_daily_history_k_AStock(date=dd);rows=[]
   while z.error_code=='0' and z.next():rows.append(z.get_row_data())
   assert z.error_code=='0' and len(rows)>=3000,(dd,z.error_code,z.error_msg,len(rows));D=pd.DataFrame(rows,columns=z.fields);assert all(k in D for k in fields);assert D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any();D.to_csv(p,index=False);new+=1;time.sleep(1.5)
  D=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});assert len(D)>=3000 and all(k in D for k in fields) and D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any()
  out.append(dict(date=dd,path=str(p.relative_to(R)).replace('\\','/'),rows=len(D),source=source,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  if len(out)%25==0:
   (O/'source_manifest_partial.json').write_text(json.dumps(out,indent=2));print('actual whole-market daily dates',len(out),len(dates),'new',new,'last',dd,flush=True)
finally:
 if lg:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(sorted(out,key=lambda x:x['date']),indent=2));print('complete',len(out),'new',new,flush=True)

