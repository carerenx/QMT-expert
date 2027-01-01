from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_external_late_rank_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True)
groups=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
codes={}
for g,f,n in groups:
 a=pd.read_csv(R/f/'audit.csv',dtype={'code':str});cc=sorted(c for c in a.loc[a.accepted,'code'] if c!='510300');assert len(cc)==n and not set(cc)&set(codes);codes.update({c:g for c in cc})
assert len(codes)==972
zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline';date='2026-11-19';a=datetime.datetime.fromisoformat(date).replace(tzinfo=zone);b=a+datetime.timedelta(days=1)
daily=pd.read_csv(R/'dot_ths_late_daily_reference_20270102/raw'/f'{date}.csv',dtype={'code':str,'tradestatus':str}).set_index('code')
(O/'protocol.json').write_text(json.dumps(dict(date=date,groups=groups,scope='one historical day; freeze ranks from 10:00 only before retrieving subsequent paths',criteria='actual trade status, median prior 20day amount>=1e8, 3<price<90, positive current volume, abs return<9.3%, highest prior 20day log volatility; absent traded quote not assumed zero',source=u),indent=2))
manifest=[]
for i,(code,g) in enumerate(codes.items()):
 sym=('sh.' if code.startswith('6') else 'sz.')+code;D=daily.loc[sym] if sym in daily.index else None;rec=dict(code=code,group=g)
 if D is None or D.tradestatus!='1':
  manifest.append(dict(**rec,actual=False,reason='source missing' if D is None else 'suspended'));continue
 market='17' if code.startswith('6') else '33';p=raw/(code+'.json');native=R/'dot_ths_native_late_minute_20270102/raw'/(code+'.json')
 body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 if native.exists():bb=native.read_bytes()
 else:
  if not p.exists():
   req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
   try:
    with urllib.request.urlopen(req,timeout=45) as f:bb=f.read()
    z=json.loads(bb)
    if z.get('status_code')!=0:
     manifest.append(dict(**rec,actual=True,reason='source status '+str(z.get('status_code'))));time.sleep(3);continue
    p.write_bytes(bb)
   except (OSError,ValueError) as ex:
    manifest.append(dict(**rec,actual=True,reason=type(ex).__name__));time.sleep(3);continue
   time.sleep(1.5)
  else:bb=p.read_bytes()
 z=json.loads(bb);L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else [];rec.update(actual=True,sha256=hashlib.sha256(bb).hexdigest())
 if not v:manifest.append(dict(**rec,reason='no quote'));continue
 assert str(L[0]['code'])==code and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);ts=pd.DatetimeIndex(pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None));assert ts.is_unique and ts.is_monotonic_increasing;T=T[ts.normalize()==pd.Timestamp(date)].copy();T.index=ts[ts.normalize()==pd.Timestamp(date)];grid=pd.DatetimeIndex(pd.Timestamp(date)+pd.to_timedelta(np.r_[570:691,781:901],unit='m'))
 if not T.index.equals(grid):manifest.append(dict(**rec,reason='grid mismatch',rows=len(T)));continue
 exact=max(abs(np.array([T.open.iloc[0],T.high.max(),T.low.min(),T.close.iloc[-1]])-D[['open','high','low','close']].astype(float).to_numpy()))<.0051
 ve=abs(T.volume.sum()/float(D.volume)-1);ae=abs(T.amount.sum()/float(D.amount)-1);t=T.iloc[30]
 manifest.append(dict(**rec,reason='ok' if exact and ve<=.01 and ae<=.01 else 'daily mismatch',rows=len(T),exact=bool(exact),volerr=ve,amterr=ae,ten=float(t.close),volume=float(t.volume)))
 if (i+1)%25==0:pd.DataFrame(manifest).to_csv(O/'rank_source_partial.csv',index=False);print('actual external one day',i+1,len(codes),'valid',sum(x.get('reason')=='ok' for x in manifest),flush=True)
pd.DataFrame(manifest).to_csv(O/'rank_source_local.csv',index=False)
result=dict(total=len(codes),reasons=pd.Series([x['reason'] for x in manifest]).value_counts().to_dict(),manifest_sha=hashlib.sha256((O/'rank_source_local.csv').read_bytes()).hexdigest());(O/'source_result.json').write_text(json.dumps(result,indent=2));print(result,flush=True)

