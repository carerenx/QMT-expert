from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_monthly_valuation_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);B=R/'dot_baostock_status_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));dates=[str(x.date()) for x in pd.Series(d,index=d).groupby(d.to_period('M')).max()];assert len(dates)==84
out=[];errors=[]
for j,dd in enumerate(dates):
 p=raw/(dd+'.csv');cached=B/'raw'/p.name
 if not p.exists() and cached.exists():p.write_bytes(cached.read_bytes())
 if not p.exists():
  ok=False
  for attempt in range(2):
   try:
    lg=bs.login();assert lg.error_code=='0',lg.error_msg
    r=bs.query_daily_history_k_AStock(date=dd);assert r.error_code=='0',r.error_msg
    rows=[]
    while r.error_code=='0' and r.next():rows.append(r.get_row_data())
    assert r.error_code=='0' and len(rows)>=3000,(r.error_code,len(rows))
    Q=pd.DataFrame(rows,columns=r.fields);assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any()
    Q.to_csv(p,index=False);ok=True
   except Exception as e:
    print('retry date',dd,type(e).__name__,str(e),flush=True);errors.append(dict(date=dd,attempt=attempt+1,error=str(e)))
   finally:
    try:bs.logout()
    except Exception:pass
   if ok:break
   time.sleep(12)
  if not ok:continue
  time.sleep(1.3)
 Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any() and len(Q)>=3000
 out.append(dict(date=dd,rows=len(Q),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
 (O/'source_manifest.json').write_text(json.dumps(dict(api='baostock.query_daily_history_k_AStock',version='0.9.4',source_doc='https://baostock.com/mainContent?file=pythonAPI.md',expected_dates=dates,files=out,errors=errors),indent=2))
 if (j+1)%5==0:print('monthly actual valuation',j+1,len(dates),flush=True)
 if len(errors)>=8:break
print('completed',len(out),'of',len(dates),'errors',len(errors),flush=True)

