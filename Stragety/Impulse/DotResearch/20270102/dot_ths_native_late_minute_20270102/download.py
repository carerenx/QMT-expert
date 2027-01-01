from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib,shutil
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_native_late_minute_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);probe=R/'dot_ths_minute_probe_20270102'
C=pd.read_csv(R/'v157'/'members.csv',dtype=str).original.dropna().tolist();assert len(C)==105 and len(set(C))==105 and set(C)=={p.stem for p in (R/'v64'/'data').glob('*.pq') if p.stem!='510300'}
etfs=['510300','510050','510500','510210','588000','159845','159915'];order=etfs+C
zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline';start='2026-08-07';end='2026-12-31';a=datetime.datetime.fromisoformat(start).replace(tzinfo=zone);b=datetime.datetime.fromisoformat(end).replace(tzinfo=zone)+datetime.timedelta(days=1);manifest=[]
for i,code in enumerate(order):
 market='20' if code.startswith('5') else '36' if code.startswith(('15','16','18')) else '17' if code.startswith('6') else '33'
 p=raw/(code+'.json')
 if not p.exists() and code=='510300':shutil.copyfile(probe/'510300_2026-08-07_2026-12-31.json',p)
 body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 if not p.exists():
  req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
  with urllib.request.urlopen(req,timeout=45) as f:bb=f.read()
  z=json.loads(bb);assert z['status_code']==0,(code,z.get('status_code'));p.write_bytes(bb);time.sleep(1.5)
 bb=p.read_bytes();z=json.loads(bb);assert z['status_code']==0;L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
 if v:
  assert str(L[0]['code'])==code and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);ts=pd.DatetimeIndex(pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None));assert ts.is_unique and ts.is_monotonic_increasing and str(ts[0].date())>=start and str(ts[-1].date())<=end
  days=ts.normalize().unique();counts=pd.Series(ts.normalize()).value_counts();manifest.append(dict(code=code,market=market,rows=len(T),days=len(days),complete=int((counts==241).sum()),first=str(ts[0]),last=str(ts[-1]),sha256=hashlib.sha256(bb).hexdigest(),bytes=len(bb)))
 else:manifest.append(dict(code=code,market=market,rows=0,days=0,complete=0,first=None,last=None,sha256=hashlib.sha256(bb).hexdigest(),bytes=len(bb)))
 if (i+1)%10==0 or i+1==len(etfs):
  (O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('actual complete files',i+1,len(order),'latest',code,manifest[-1]['days'],flush=True)
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));print('complete',len(manifest),flush=True)

