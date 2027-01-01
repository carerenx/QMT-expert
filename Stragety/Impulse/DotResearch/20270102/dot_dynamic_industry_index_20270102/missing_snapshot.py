from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_industry_index_20270102';raw=O/'raw';B=R/'dot_baostock_status_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
dd='2021-09-30'; lg=bs.login();assert lg.error_code=='0'
try:
 r=bs.query_zz500_stocks(date=dd);rows=[]
 while r.error_code=='0' and r.next():rows.append(r.get_row_data())
 q=pd.DataFrame(rows,columns=r.fields);print('actual',r.error_code,r.error_msg,len(q),q.updateDate.unique(),q.code.nunique(),flush=True)
 if len(q)>=450 and len(q)<=500 and not q.code.duplicated().any() and (q.updateDate<=dd).all():
  p=raw/f'zz500_{dd}.csv';q.to_csv(p,index=False);m=json.loads((O/'source_manifest.json').read_text());m['files'].append(dict(date=dd,kind='zz500',rows=len(q),update_dates=sorted(q.updateDate.unique()),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size));(O/'source_manifest.json').write_text(json.dumps(m,indent=2),encoding='utf8')
finally:bs.logout()

