from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_cross_asset_minute_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);SRC=R/'dot_cross_asset_20270102'
codes=['511010','511260','518880','159934'];zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline';start='2026-08-21';end='2026-12-31';a=datetime.datetime.fromisoformat(start).replace(tzinfo=zone);b=datetime.datetime.fromisoformat(end).replace(tzinfo=zone)+datetime.timedelta(days=1)
result=[];rows=[]
for c in codes:
 market='20' if c.startswith('5') else '36';p=raw/(c+'.json');body={'code_list':[{'codes':[c],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 if not p.exists():
  req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
  with urllib.request.urlopen(req,timeout=45) as f:bb=f.read()
  z=json.loads(bb);assert z['status_code']==0;p.write_bytes(bb);time.sleep(1.5)
 bb=p.read_bytes();z=json.loads(bb);L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
 if not v:result.append(dict(code=c,rows=0,sha256=hashlib.sha256(bb).hexdigest()));continue
 assert str(L[0]['code'])==c and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields']
 T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T['date']=T.time.dt.normalize();assert T.time.is_unique and T.time.is_monotonic_increasing
 Q=json.loads((SRC/(c+'_daily.json')).read_text());D=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in Q],columns=['date','open','close','high','low','volume','amount']).set_index('date');D.volume*=100
 for dt,W in T.groupby('date'):
  day=str(dt.date());x=W[['open','high','low','close','volume','amount']].to_numpy(float);grid=len(W)==241 and np.array_equal(W.time.dt.hour.to_numpy()*60+W.time.dt.minute.to_numpy(),np.r_[570:691,781:901]);d=D.loc[day];actual=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);diff=float(abs(actual-d[['open','high','low','close']].to_numpy()).max());ve=abs(x[:,4].sum()/d.volume-1);ae=abs(x[:,5].sum()/d.amount-1);v0=x[:,4]>0;bad=int(((x[v0,5]/x[v0,4]<x[v0,2]-.011)|(x[v0,5]/x[v0,4]>x[v0,1]+.011)).sum());rows.append(dict(code=c,date=day,rows=len(W),grid=grid,ohlc_diff=diff,volume_rel=ve,amount_rel=ae,bad_avg=bad))
 result.append(dict(code=c,rows=len(T),days=T.date.nunique(),first=str(T.time.iloc[0]),last=str(T.time.iloc[-1]),sha256=hashlib.sha256(bb).hexdigest()))
A=pd.DataFrame(rows);A.to_csv(O/'source_audit.csv',index=False);G=A.groupby('code').agg(days=('date','size'),complete=('grid','sum'),exact=('ohlc_diff',lambda x:(x<.00051).sum()),volume_1pct=('volume_rel',lambda x:(x<=.01).sum()),amount_1pct=('amount_rel',lambda x:(x<=.01).sum()),bad_avg=('bad_avg','sum')).reset_index();G.to_csv(O/'summary.csv',index=False);(O/'source_manifest.json').write_text(json.dumps(result,indent=2));print(G.to_string(index=False));print(json.dumps(result,indent=2),flush=True)

