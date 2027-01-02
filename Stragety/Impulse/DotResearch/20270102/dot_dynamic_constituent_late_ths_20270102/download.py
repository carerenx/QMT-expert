from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_ths_20270102';raw=O/'raw';raw.mkdir(exist_ok=True)
P=R/'research/dot_dynamic_constituent_late_sina_20270102'
W=pd.read_csv(P/'frozen_windows.csv',dtype={'code':str});assert W.date.nunique()==4 and W.symbol.nunique()==34
# Frozen order: newest date first, then code; one ordinary request for each required stock-date interval only. Same public actual minute source previously used successfully in study148.
order=W.groupby('symbol').date.max().sort_values(ascending=False,kind='stable').index;zone=datetime.timezone(datetime.timedelta(hours=8))
u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline'
protocol=dict(scope='Use independent public real 1m late data for 34 frozen stocks in four actual late events, after previously unauditable Sina 5m or 15m. Newest date first then code, only actual required window per ticker, one normal request each, no retries or bypass if source fails. Check actual daily OHLC/volume/amount, frozen 10am quote and true prior reference; no synthetic data. Source from study148. No change to candidate or target.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));out=[];fail=[]
for sym in order:
 w=W[W.symbol==sym];start=w.date.min();end=w['last'].max();a=datetime.datetime.fromisoformat(start).replace(tzinfo=zone);b=datetime.datetime.fromisoformat(end).replace(tzinfo=zone)+datetime.timedelta(days=1)
 code=sym[3:];market='17' if code.startswith('6') else '33';body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 try:
  req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
  with urllib.request.urlopen(req,timeout=45) as f:bb=f.read()
  z=json.loads(bb);assert z['status_code']==0,(code,z.get('status_code'));L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
  if v:
   assert str(L[0]['code'])==code and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);ts=pd.DatetimeIndex(pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None));assert ts.is_unique and ts.is_monotonic_increasing
   T['timestamp']=ts;T['date']=ts.strftime('%Y-%m-%d');T=T[T.date.between(start,end)];counts=T.groupby('date').size();T.to_parquet(O/(sym+'.parquet'),index=False)
   r=dict(symbol=sym,start=start,end=end,rows=len(T),days=len(counts),complete=int((counts==241).sum()),first=str(T.timestamp.min()),last=str(T.timestamp.max()))
  else:r=dict(symbol=sym,start=start,end=end,rows=0,days=0,complete=0,first=None,last=None)
  (raw/(sym+'.json')).write_bytes(bb);r.update(sha256=hashlib.sha256(bb).hexdigest(),bytes=len(bb));out.append(r);print('verified',len(out),len(order),sym,r['days'],r['complete'],flush=True);time.sleep(1.5)
 except Exception as e:
  fail.append(dict(symbol=sym,error=repr(e)));print('STOP first error',sym,repr(e),flush=True);break
 (O/'source_manifest.json').write_text(json.dumps(out,indent=2))
(O/'source_manifest.json').write_text(json.dumps(out,indent=2));(O/'result.json').write_text(json.dumps(dict(requested=len(order),responses=len(out),failures=fail,rows=sum(x['rows'] for x in out),complete_stock_days=sum(x['complete'] for x in out)),indent=2));print((O/'result.json').read_text())
