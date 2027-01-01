from pathlib import Path
import pandas as pd,numpy as np,urllib.request,json,datetime,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dip_diverse_late_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);RANK=R/'dot_ths_external_late_rank_20270102';U=R/'dot_ths_late_daily_reference_20270102'
freeze=O/'frozen_targets_local.json';fr=[dict(group=x['group'],ranked_targets=x['diverse']) for x in json.loads(freeze.read_text())];sha=hashlib.sha256(freeze.read_bytes()).hexdigest();assert len(fr)==7 and all(len(x['ranked_targets'])==5 for x in fr)
codes={c:g['group'] for g in fr for c in g['ranked_targets']};assert len(codes)==35
zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline';start='2026-11-19';end='2026-12-31';a=datetime.datetime.fromisoformat(start).replace(tzinfo=zone);b=datetime.datetime.fromisoformat(end).replace(tzinfo=zone)+datetime.timedelta(days=1)
D=json.loads((U/'source_manifest.json').read_text());dates=[z['date'] for z in D if z['date']>=start];daily={}
for z in D:
 p=U/'raw'/(z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];daily[z['date']]=pd.read_csv(p,dtype={'code':str,'tradestatus':str}).set_index('code')
(O/'protocol.json').write_text(json.dumps(dict(frozen_rank_sha=sha,groups=len(fr),selected=len(codes),date_range=[start,end],rule='retrieve only already frozen 35 names, only new eight not already verified; reuse historical selected raw; validate every real traded date OHLC, volume and amount; if any actual traded grid missing, keep missing, no invented minute; source source API no auth'),indent=2))
manifest=[];audit=[];actions=[]
for i,(c,g) in enumerate(codes.items()):
 market='17' if c.startswith('6') else '33';p=raw/(c+'.json');native=R/'dot_ths_native_late_minute_20270102/raw'/(c+'.json'); old=R/'dot_ths_external_late_replay_20270102/raw'/(c+'.json'); native=old if old.exists() else native;symbol=('sh.' if c.startswith('6') else 'sz.')+c
 body={'code_list':[{'codes':[c],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 if native.exists():bb=native.read_bytes()
 else:
  if not p.exists():
   req=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
   with urllib.request.urlopen(req,timeout=45) as f:bb=f.read()
   z=json.loads(bb);assert z['status_code']==0;p.write_bytes(bb);time.sleep(1.5)
  else:bb=p.read_bytes()
 z=json.loads(bb);L=z.get('data',{}).get('quote_data',[]);v=L[0].get('value',[]) if L else []
 if len(v):
  assert str(L[0]['code'])==c and str(L[0]['market'])==market and L[0]['data_fields']==body['data_fields'];T=pd.DataFrame(v,columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T['date']=T.time.dt.strftime('%Y-%m-%d');assert T.time.is_unique and T.time.is_monotonic_increasing
 else:T=pd.DataFrame(columns=['date'])
 one=RANK/'rank_source_local.csv';rank=pd.read_csv(one,dtype={'code':str}).set_index('code').loc[c];assert rank.reason=='ok'
 prior=None
 for day in dates:
  Q=daily[day].loc[symbol];actual=Q.tradestatus=='1';W=T[T.date==day];rec=dict(group=g,code=c,date=day,actual=actual,rows=len(W))
  if prior is not None and abs(float(Q.preclose)-prior)>.0051:actions.append(dict(group=g,code=c,date=day,reference=float(Q.preclose),prior_close=prior))
  prior=float(Q.close)
  if not len(W):audit.append(dict(**rec,grid=False,daily_match=False,reason='missing_traded' if actual else 'suspended_no_quote'));continue
  x=W[['open','high','low','close','volume','amount']].to_numpy(float);ok=len(x)==241 and np.array_equal(W.time.dt.hour.to_numpy()*60+W.time.dt.minute.to_numpy(),np.r_[570:691,781:901]);diff=float(abs(np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]])-Q[['open','high','low','close']].astype(float).to_numpy()).max());ve=abs(x[:,4].sum()/float(Q.volume)-1) if actual else np.nan;ae=abs(x[:,5].sum()/float(Q.amount)-1) if actual else np.nan;match=bool(actual and ok and diff<.0051 and ve<=.01 and ae<=.01)
  if day==start:assert match and abs(x[30,3]-float(rank.ten))<1e-10 and x[30,4]==float(rank.volume),(g,c,x[30,3],rank.ten)
  audit.append(dict(**rec,grid=ok,daily_match=match,ohlc_diff=diff,volume_rel=ve,amount_rel=ae,reason='ok' if match else 'mismatch'))
 manifest.append(dict(group=g,code=c,rows=len(T),sha256=hashlib.sha256(bb).hexdigest(),first=str(T.time.iloc[0]) if len(T) else None,last=str(T.time.iloc[-1]) if len(T) else None))
 if (i+1)%5==0:print('frozen names',i+1,len(codes),flush=True)
A=pd.DataFrame(audit);A.to_csv(O/'audit_local.csv',index=False);pd.DataFrame(actions,columns=['group','code','date','reference','prior_close']).to_csv(O/'potential_actions_local.csv',index=False);G=A.groupby('group').agg(stock_days=('date','size'),actual=('actual','sum'),verified=('daily_match','sum'),missing_traded=('reason',lambda x:(x=='missing_traded').sum()),suspensions=('reason',lambda x:(x=='suspended_no_quote').sum()),mismatches=('reason',lambda x:(x=='mismatch').sum())).reset_index();G.to_csv(O/'source_aggregate.csv',index=False);(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));(O/'source_result.json').write_text(json.dumps(dict(frozen_sha=sha,groups=len(fr),names=len(codes),audited_stock_days=len(A),verified=int(A.daily_match.sum()),actions=len(actions)),indent=2));print(G.to_string(index=False));print('actions',actions,flush=True)

