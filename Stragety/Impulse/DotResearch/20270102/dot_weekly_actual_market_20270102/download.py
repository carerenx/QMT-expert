from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,socket,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_weekly_actual_market_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True)
U=np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz');d=pd.DatetimeIndex(pd.to_datetime(U['dates']));dates=pd.Series(d,index=d).groupby(d.to_period('W-FRI')).max().dt.strftime('%Y-%m-%d').tolist()
assert len(dates)>340 and dates[0]=='2020-01-03' and dates[-1]=='2026-12-31'
sys.path.insert(0,str(R/'dot_baostock_status_20270102'/'lib'));socket.setdefaulttimeout(55);import baostock as bs
cache=[R/'dot_baostock_monthly_valuation_20270102'/'raw',R/'dot_baostock_status_20270102'/'raw',R/'dot_pulse_actual_breadth_source_20270102'/'raw',R/'dot_v193_breadth_extra_20270102'/'raw',R/'dot_native_jump_breadth_source_20270102'/'raw',R/'dot_pulse_breadth_2020_extra_20270102'/'raw'];manifest=[];new=0;lg=False
try:
 for i,dd in enumerate(dates):
  p=raw/(dd+'.csv');kind='existing'
  if not p.exists():
   for f in cache:
    q=f/p.name
    if q.exists():
     D=pd.read_csv(q,dtype=str)
     if len(D)>=3000 and all(x in D for x in ['date','code','open','high','low','close','preclose','tradestatus','isST']):p.write_bytes(q.read_bytes());kind='cache';break
  if not p.exists():
   # Renew provider session in normal cadence, stop on non-success and retain verified files.
   if not lg:
    ans=bs.login();assert ans.error_code=='0';lg=True
   ans=bs.query_daily_history_k_AStock(date=dd);rows=[]
   while ans.error_code=='0' and ans.next():rows.append(ans.get_row_data())
   if ans.error_code!='0' or len(rows)<3000:raise RuntimeError((dd,ans.error_code,ans.error_msg,len(rows)))
   D=pd.DataFrame(rows,columns=ans.fields);assert D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any();D.to_csv(p,index=False);kind='new';new+=1;time.sleep(1.5)
   if new%25==0:bs.logout();lg=False;time.sleep(2)
  D=pd.read_csv(p);assert len(D)>=3000 and D.date.nunique()==1 and D.date.iloc[0]==dd and not D.code.duplicated().any()
  manifest.append(dict(date=dd,rows=len(D),kind=kind,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  if (i+1)%25==0:(O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('weekly actual dates',i+1,len(dates),'new',new,flush=True)
finally:
 if lg:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(dict(dates=dates,files=manifest,new_requests=new),indent=2));print('weekly complete',len(dates),'new',new,flush=True)

