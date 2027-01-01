from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_external_late_60day_reference_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);U=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');d=pd.DatetimeIndex(pd.to_datetime(U['dates']));i=d.get_loc(pd.Timestamp('2026-11-19'));dates=d[i-60:i+1];assert len(dates)==61
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
cache=[R/'dot_ths_late_daily_reference_20270102/raw',R/'dot_baostock_monthly_valuation_20270102/raw',R/'dot_baostock_status_20270102/raw',R/'dot_pulse_actual_breadth_source_20270102/raw',R/'dot_native_jump_breadth_source_20270102/raw',R/'dot_weekly_actual_market_20270102/raw'];out=[];lg=False;new=0
try:
 for dd in dates.strftime('%Y-%m-%d'):
  p=raw/(dd+'.csv')
  if not p.exists():
   for f in cache:
    q=f/p.name
    if q.exists():
     D=pd.read_csv(q,dtype=str)
     if len(D)>=3000 and all(x in D for x in ['date','code','open','high','low','close','preclose','tradestatus','isST','volume','amount']):p.write_bytes(q.read_bytes());break
  if not p.exists():
   if not lg:
    z=bs.login();assert z.error_code=='0';lg=True
   z=bs.query_daily_history_k_AStock(date=dd);rows=[]
   while z.error_code=='0' and z.next():rows.append(z.get_row_data())
   assert z.error_code=='0' and len(rows)>=3000;D=pd.DataFrame(rows,columns=z.fields);assert D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any();D.to_csv(p,index=False);new+=1;time.sleep(1.5)
  D=pd.read_csv(p);assert len(D)>=3000 and D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any();out.append(dict(date=dd,rows=len(D),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  if len(out)%10==0:print('actual prior daily snapshots',len(out),len(dates),'new',new,flush=True)
finally:
 if lg:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(out,indent=2));print('complete',len(out),'new',new,flush=True)

