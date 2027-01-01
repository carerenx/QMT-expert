from pathlib import Path
import sys,socket,json,hashlib,pandas as pd,time,inspect
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');A=R/'dot_baostock_status_20270102';O=R/'dot_baostock_new_channels_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(A/'lib'));socket.setdefaulttimeout(55);import baostock as bs
print('signatures',inspect.signature(bs.query_stock_industry),inspect.signature(bs.query_hs300_stocks),inspect.signature(bs.query_zz500_stocks),flush=True)
calls=[]
for c in ['sz.300209','sz.002812','sh.600519','sh.510300']:
 calls.append(('five_min_'+c,lambda c=c:bs.query_history_k_data_plus(c,'date,time,code,open,high,low,close,volume,amount,adjustflag',start_date='2026-07-06',end_date='2026-12-31',frequency='5',adjustflag='3')))
for dd in ['2020-12-31','2026-12-31']:
 calls.extend([('industry_'+dd,lambda dd=dd:bs.query_stock_industry(date=dd)),('hs300_'+dd,lambda dd=dd:bs.query_hs300_stocks(date=dd)),('zz500_'+dd,lambda dd=dd:bs.query_zz500_stocks(date=dd))])
out=[]
for key,call in calls:
 try:
  lg=bs.login();assert lg.error_code=='0',lg.error_msg
  r=call();assert r.error_code=='0',r.error_msg;rows=[]
  while r.error_code=='0' and r.next():rows.append(r.get_row_data())
  p=O/(key+'.csv');df=pd.DataFrame(rows,columns=r.fields);df.to_csv(p,index=False)
  x=dict(query=key,rows=len(rows),fields=r.fields,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),sample=df.iloc[0].to_dict() if len(df) else None,last=df.iloc[-1].to_dict() if len(df) else None)
  out.append(x);print(key,len(rows),r.fields,str(x['sample'])[:300],str(x['last'])[:200],flush=True)
 except Exception as e:out.append(dict(query=key,error=str(e)));print(key,type(e).__name__,str(e),flush=True)
 finally:
  try:bs.logout()
  except Exception:pass
 (O/'source_manifest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf8');time.sleep(1.0)
