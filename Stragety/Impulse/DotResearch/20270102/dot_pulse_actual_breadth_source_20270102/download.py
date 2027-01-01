from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_actual_breadth_source_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);B=R/'dot_baostock_status_20270102';M=R/'dot_baostock_monthly_valuation_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));P=pd.read_csv(R/'v319/paths.csv');dates=[];events=sorted(pd.to_datetime(P.start.astype(str),format='%Y%m%d').unique());assert len(events)==41
for e in events:dates.append(str(d[d.get_loc(e)-1].date()))
dates=sorted(set(dates));out=[];errors=[]
for i,dd in enumerate(dates):
 p=raw/(dd+'.csv')
 for cache in [M/'raw'/p.name,B/'raw'/p.name]:
  if not p.exists() and cache.exists():p.write_bytes(cache.read_bytes())
 if not p.exists():
  ok=False
  for attempt in range(2):
   try:
    lg=bs.login();assert lg.error_code=='0',lg.error_msg;r=bs.query_daily_history_k_AStock(date=dd);rows=[]
    while r.error_code=='0' and r.next():rows.append(r.get_row_data())
    assert r.error_code=='0' and len(rows)>=3000
    Q=pd.DataFrame(rows,columns=r.fields);assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any();Q.to_csv(p,index=False);ok=True
   except Exception as e:errors.append(dict(date=dd,attempt=attempt+1,error=str(e)));print('retry',dd,str(e),flush=True)
   finally:
    try:bs.logout()
    except Exception:pass
   if ok:break
   time.sleep(12)
  if not ok:continue
  time.sleep(1.3)
 Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any() and len(Q)>=3000
 out.append(dict(date=dd,rows=len(Q),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()));(O/'source_manifest.json').write_text(json.dumps(dict(api='baostock.query_daily_history_k_AStock',expected_dates=dates,files=out,errors=errors,signal_dates=[str(pd.Timestamp(t).date()) for t in events]),indent=2))
 if (i+1)%5==0:print('prior event dates',i+1,len(dates),flush=True)
 if len(errors)>=8:break
print('complete',len(out),'of',len(dates),'errors',len(errors),flush=True)

