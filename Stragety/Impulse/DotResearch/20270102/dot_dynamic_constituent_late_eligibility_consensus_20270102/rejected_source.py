from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_eligibility_consensus_20270102';raw=O/'raw';raw.mkdir(exist_ok=True);P=R/'research/dot_dynamic_constituent_late_ths_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_target_freeze_20270102';Q=pd.read_csv(D/'observed_rank.csv',dtype={'code':str});Q=Q[(Q.date>'2026-08-06')&~Q.valid].sort_values(['date','code'],ascending=[False,True]);assert len(Q)==13 and (Q.actual5m_price>90).all()
zone=datetime.timezone(datetime.timedelta(hours=8));url='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline';out=[];fail=[]
M=json.loads((P/'source_manifest.json').read_text());m={a['symbol']:a for a in M}
for row in Q.drop_duplicates(['date','code']).itertuples():
 code=row.code;sym=('sz.' if code.startswith('00') else 'sh.')+code;d=row.date;f=P/(sym+'.parquet')
 try:
  # If original required window already covers signal date, rely on its observed response without a redundant request.
  if sym in m and m[sym]['start']<=d<=m[sym]['end']:
   T=pd.read_parquet(f) if f.exists() else pd.DataFrame();T=T[T.date==d] if len(T) else T
   out.append(dict(symbol=sym,date=d,rows=len(T),source='selected-window',sha=m[sym]['sha256']));continue
  a=datetime.datetime.fromisoformat(d).replace(tzinfo=zone);b=a+datetime.timedelta(days=1);market='17' if code.startswith('6') else '33'
  body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
  req=urllib.request.Request(url,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
  with urllib.request.urlopen(req,timeout=45) as r:bb=r.read()
  z=json.loads(bb);assert z['status_code']==0;L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
  if v:
   assert str(L[0]['code'])==code and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);ts=pd.DatetimeIndex(pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None));assert ts.is_unique;T['timestamp']=ts;T['date']=ts.strftime('%Y-%m-%d');T=T[T.date==d].copy();T.to_parquet(O/(sym+'_'+d+'.parquet'),index=False)
  else:T=pd.DataFrame()
  p=raw/(sym+'_'+d+'.json');p.write_bytes(bb);out.append(dict(symbol=sym,date=d,rows=len(T),source='new-single-day',sha=hashlib.sha256(bb).hexdigest()));print(d,sym,len(T),flush=True);time.sleep(1.5)
 except Exception as e:fail.append(dict(symbol=sym,date=d,error=repr(e)));print('STOP',repr(e),flush=True);break
(O/'rejected_manifest.json').write_text(json.dumps(out,indent=2));(O/'rejected_result.json').write_text(json.dumps(dict(queries=len(Q),responses=len(out),failures=fail,complete=sum(a['rows']==241 for a in out)),indent=2));print((O/'rejected_result.json').read_text(),flush=True)
