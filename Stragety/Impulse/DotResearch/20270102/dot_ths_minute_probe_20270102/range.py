from pathlib import Path
import urllib.request,json,datetime,time,pandas as pd,numpy as np,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_minute_probe_20270102';zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline'
for code,market,start,end in [('510300','20','2026-11-01','2026-11-30'),('510300','20','2026-12-01','2026-12-31'),('510300','20','2026-10-28','2026-10-30'),('600519','17','2026-11-01','2026-11-30')]:
 a=datetime.datetime.fromisoformat(start).replace(tzinfo=zone);b=datetime.datetime.fromisoformat(end).replace(tzinfo=zone)+datetime.timedelta(days=1)
 body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
 with urllib.request.urlopen(req,timeout=30) as f:raw=f.read()
 p=O/(code+'_'+start+'_'+end+'.json');p.write_bytes(raw);z=json.loads(raw);L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
 if v:
  assert z['status_code']==0 and str(L[0]['code'])==code and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T['date']=T.time.dt.normalize();assert T.time.is_monotonic_increasing and T.time.is_unique
  print(code,start,end,'bars',len(T),'dates',T.date.nunique(),'first',T.time.iloc[0],'last',T.time.iloc[-1],'241 days',(T.groupby('date').size()==241).sum(), 'sha',hashlib.sha256(raw).hexdigest(),flush=True)
  T.to_csv(O/(code+'_'+start+'_'+end+'.csv'),index=False)
 else:print(code,start,end,'no data',flush=True)
 time.sleep(1.5)

