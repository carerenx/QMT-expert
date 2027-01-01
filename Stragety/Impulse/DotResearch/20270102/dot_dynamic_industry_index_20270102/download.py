from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_industry_index_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);B=R/'dot_baostock_status_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
dates=['2019-12-31']+[f'{y}-{m}' for y in range(2020,2027) for m in ['03-31','06-30','09-30','12-31']]
assert len(dates)==29
out=[];errors=[]
for i,dd in enumerate(dates):
 for kind,call in [('industry',bs.query_stock_industry),('hs300',bs.query_hs300_stocks),('zz500',bs.query_zz500_stocks)]:
  p=raw/f'{kind}_{dd}.csv';cached=R/'dot_baostock_new_channels_20270102'/p.name
  if not p.exists() and cached.exists():p.write_bytes(cached.read_bytes())
  if not p.exists():
   ok=False
   for attempt in range(2):
    try:
     lg=bs.login();assert lg.error_code=='0',lg.error_msg
     r=call(date=dd);assert r.error_code=='0',r.error_msg;rows=[]
     while r.error_code=='0' and r.next():rows.append(r.get_row_data())
     q=pd.DataFrame(rows,columns=r.fields);assert len(q)>0 and not q.code.duplicated().any() and (q.updateDate<=dd).all()
     if kind!='industry':assert len(q)==(300 if kind=='hs300' else 500)
     else:assert len(q)>=3000
     q.to_csv(p,index=False);ok=True
    except Exception as e:errors.append(dict(date=dd,kind=kind,attempt=attempt+1,error=str(e)));print('retry',dd,kind,str(e),flush=True)
    finally:
     try:bs.logout()
     except Exception:pass
    if ok:break
    time.sleep(12)
   if not ok:continue
   time.sleep(.8)
  q=pd.read_csv(p,dtype={'code':str,'updateDate':str})
  out.append(dict(date=dd,kind=kind,rows=len(q),update_dates=sorted(q.updateDate.unique()),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  (O/'source_manifest.json').write_text(json.dumps(dict(dates=dates,files=out,errors=errors),indent=2),encoding='utf8')
  if len(errors)>=8:break
 if len(errors)>=8:break
 if (i+1)%3==0:print('dynamic quarterly selection',i+1,len(dates),'files',len(out),flush=True)
print('source snapshots',len(out),'of',len(dates)*3,'errors',len(errors),flush=True)
