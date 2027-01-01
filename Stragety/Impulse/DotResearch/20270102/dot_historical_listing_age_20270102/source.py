from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_listing_age_20270102';O.mkdir(exist_ok=True)
sys.path.insert(0,str(R/'dot_baostock_status_20270102'/'lib'));socket.setdefaulttimeout(55);import baostock as bs
p=O/'stock_basic.csv'
if not p.exists():
 lg=bs.login();assert lg.error_code=='0'
 try:
  r=bs.query_stock_basic();rows=[]
  while r.error_code=='0' and r.next():rows.append(r.get_row_data())
  print('basic status',r.error_code,r.error_msg,len(rows),flush=True);assert r.error_code=='0' and len(rows)>3000
  A=pd.DataFrame(rows,columns=r.fields);assert not A.code.duplicated().any();A.to_csv(p,index=False)
 finally:bs.logout()
A=pd.read_csv(p,dtype=str);U=np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz');C=set(U['codes']);B=A[A.code.isin(C)].copy();B['ipoDate']=pd.to_datetime(B.ipoDate,errors='coerce');D=pd.DatetimeIndex(pd.to_datetime(U['dates']));V=U['valid'];first=np.argmax(V,axis=0);mapped=dict(zip(U['codes'],first));B['first_raw']=B.code.map(lambda c:D[mapped[c]])
# Listing date is stable historical origin, not current status/name, or future outDate.
N=B[B.ipoDate>=D[0]];dif=(N.first_raw-N.ipoDate).dt.days
res=dict(source_rows=len(A),universe=len(C),matched=len(B),valid_ipo=int(B.ipoDate.notna().sum()),new_since_source=len(N),within3=int((dif.abs()<=3).sum()),min_diff=int(dif.min()),max_diff=int(dif.max()),future_mismatch=int((dif<0).sum()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True);print(N.loc[dif.abs()>3,['code','ipoDate','first_raw']].head(20).to_string(index=False))


