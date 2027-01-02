from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_historical_stock_5m_probe_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_source_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='prior ETF 2020 minute source empty does not establish historical stock coverage. Narrow one-traded-day stock probes 2020/2021/2022/2024/2025 and known2026 control, normal documented public endpoint, no retry if unsupported/error. Validate actual 48 bars and daily actual open/close/volume/amount; only use real 5m, no 1m reconstruction.',document='https://www.baostock.com/mainContent?file=stockKData.md')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
A=np.load(U/'official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};grid=np.r_[575:691:5,785:901:5];fields='date,time,code,open,high,low,close,volume,amount,adjustflag';rows=[];lg=bs.login();assert lg.error_code=='0'
try:
 for c,d in [('sh.600000','2020-02-07'),('sh.600519','2021-01-06'),('sh.600000','2022-02-08'),('sh.600519','2024-01-02'),('sh.600000','2025-01-02'),('sh.600519','2026-09-22')]:
  j=di[d];k=ci[c];assert A['trade'][j,k]==1
  q=bs.query_history_k_data_plus(c,fields,start_date=d,end_date=d,frequency='5',adjustflag='3');t=[]
  while q.error_code=='0' and q.next():t.append(q.get_row_data())
  f=raw/(c+'_'+d+'.csv');Q=pd.DataFrame(t,columns=q.fields if len(q.fields) else fields.split(','));Q.to_csv(f,index=False);ok=False
  if len(Q)==48:
   clk=Q.time.str[8:10].astype(int)*60+Q.time.str[10:12].astype(int);op=float(Q.open.iloc[0]);cl=float(Q.close.iloc[-1]);vol=Q.volume.astype(float).sum();amt=Q.amount.astype(float).sum()
   ok=np.array_equal(clk,grid) and abs(op-A['open'][j,k])<=.0051 and abs(cl-A['close'][j,k])<=.0051 and abs(vol/A['volume'][j,k]-1)<=.01 and abs(amt/A['amount'][j,k]-1)<=.01
  rows.append(dict(code=c,date=d,error=q.error_code,rows=len(Q),daily_match=bool(ok),sha=hashlib.sha256(f.read_bytes()).hexdigest(),file=f.name));print(rows[-1],flush=True)
  if q.error_code!='0':break
  time.sleep(1.5)
finally:bs.logout()
pd.DataFrame(rows).to_csv(O/'probe.csv',index=False);(O/'result.json').write_text(json.dumps(dict(probes=len(rows),matches=sum(x['daily_match'] for x in rows),first_supported=next((x['date'] for x in rows if x['daily_match']),None)),indent=2))

