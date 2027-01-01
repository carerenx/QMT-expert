from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_status_20270102';raw=O/'raw';raw.mkdir(exist_ok=True);sys.path.insert(0,str(O/'lib'));socket.setdefaulttimeout(20);import baostock as bs
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));dates=[str(x.date()) for x in d[d>=pd.Timestamp('2026-11-16')]];assert len(dates)==34
lg=bs.login();assert lg.error_code=='0',lg.error_msg
out=[];errs=[]
try:
 for j,dd in enumerate(dates):
  p=raw/(dd+'.csv')
  if not p.exists():
   r=bs.query_daily_history_k_AStock(date=dd);assert r.error_code=='0',r.error_msg
   rows=[]
   while r.error_code=='0' and r.next():rows.append(r.get_row_data())
   assert r.error_code=='0' and len(rows)>=4000
   Q=pd.DataFrame(rows,columns=r.fields);assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any()
   Q.to_csv(p,index=False);time.sleep(.5)
  else:Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str})
  assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any()
  out.append(dict(date=dd,rows=len(Q),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
  (O/'source_manifest.json').write_text(json.dumps(dict(api='baostock.query_daily_history_k_AStock',version='0.9.4',source_doc='https://baostock.com/mainContent?file=pythonAPI.md',files=out),indent=2))
  if (j+1)%5==0:print('actual daily status',j+1,len(dates),flush=True)
finally:bs.logout()
print('status daily complete',len(out))
