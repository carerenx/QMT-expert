from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_jump_breadth_source_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);B=R/'dot_baostock_status_20270102';M=R/'dot_baostock_monthly_valuation_20270102';U=R/'dot_pulse_actual_breadth_source_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
P=pd.read_csv(R/'v193/original/strict/minutes.csv');X=P[(P['mode']=='jump')&(P.left==2)];assert len(X)==37
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));dates={str(d[d.get_loc(pd.Timestamp(dd))-1].date()):dd for dd in X.day};assert len(dates)==37
out=[]
for dd,signal in dates.items():
 p=raw/(dd+'.csv')
 for cache in [U/'raw'/p.name,M/'raw'/p.name,B/'raw'/p.name,R/'dot_v193_breadth_extra_20270102'/'raw'/p.name]:
  if not p.exists() and cache.exists():p.write_bytes(cache.read_bytes())
 if not p.exists():
  lg=bs.login();assert lg.error_code=='0'
  try:
   r=bs.query_daily_history_k_AStock(date=dd);rows=[]
   while r.error_code=='0' and r.next():rows.append(r.get_row_data())
   assert r.error_code=='0' and len(rows)>=3000;Q=pd.DataFrame(rows,columns=r.fields);assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any();Q.to_csv(p,index=False)
  finally:bs.logout()
  time.sleep(1.4)
  print('new',dd,len(Q),flush=True)
 Q=pd.read_csv(p);out.append(dict(date=dd,signal=signal,rows=len(Q),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
(O/'source_manifest.json').write_text(json.dumps(out,indent=2));print('complete',len(out),flush=True)

