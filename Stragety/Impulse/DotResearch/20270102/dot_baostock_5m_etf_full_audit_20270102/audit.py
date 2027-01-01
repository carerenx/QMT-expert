from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_5m_etf_full_audit_20270102';O.mkdir(exist_ok=True);P=R/'dot_baostock_5m_etf_full_20270102'
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F'];sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
codes=['510300','510050','510210','510500','588000','159845','159915'];grid=np.r_[575:691:5,785:901:5];assert len(grid)==48
daily=[];match=[];signals=[];mat={}
for c in codes:
 sym=('sz.' if c.startswith('15') else 'sh.')+c;q=pd.read_csv(P/(sym+'_local.csv'),dtype={'time':str,'code':str});q['clock']=q.time.str[8:12].str[:2].astype(int)*60+q.time.str[10:12].astype(int);dates=sorted(q.date.unique());assert len(dates)==(123 if c=='510300' else 99)
 z=q[['open','high','low','close','volume','amount']].to_numpy(float).reshape(-1,48,6);assert all(np.array_equal(v,grid) for v in q.clock.to_numpy().reshape(-1,48));mat[c]=(dates,z)
 D=F[c].reindex(pd.to_datetime(dates));A=np.stack([z[:,0,0],z[:,:,1].max(1),z[:,:,2].min(1),z[:,-1,3]],axis=1);B=D[['open','high','low','close']].to_numpy();vol=z[:,:,4].sum(1);amt=z[:,:,5].sum(1);err=abs(A-B).max(1)
 # Existing old raw minute and new THS exact actual timestamp sources, independent of new BaoStock.
 T=pq.ParquetFile(R/'dot_etf_expansion_20270102'/(c+'.parquet')).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T=T[T.timestamp>=pd.Timestamp('2026-07-06')].copy();T['date']=T.timestamp.dt.strftime('%Y-%m-%d');L={k:v for k,v in T.groupby('date')}
 raw=R/'dot_ths_native_late_minute_20270102/raw'/(c+'.json')
 if raw.exists():
  v=json.loads(raw.read_bytes()).get('data',{}).get('quote_data',[]);vv=v[0].get('value',[]) if v else []
  W=pd.DataFrame(vv,columns=['timestamp','open','high','low','close','volume','turnover']);W['timestamp']=pd.to_datetime(W.timestamp,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);W['date']=W.timestamp.dt.strftime('%Y-%m-%d')
  for k,v in W.groupby('date'):
   if len(v)==241 and k not in L:L[k]=v
 for i,dt in enumerate(dates):
  badavg=int(((z[i,:,4]>0)&((z[i,:,5]/np.maximum(z[i,:,4],1)<z[i,:,2]-.002)|(z[i,:,5]/np.maximum(z[i,:,4],1)>z[i,:,1]+.002))).sum())
  daily.append(dict(code=c,date=dt,bars=48,ohlc_maxerr=err[i],daily_match=bool(err[i]<=.0011),volume_rel=abs(vol[i]/float(D.volume.iloc[i])-1),amount_rel=abs(amt[i]/float(D.amount.iloc[i])-1),invalid_avg=badavg,close=z[i,-1,3]))
  if dt in L:
   V=L[dt];clock=V.timestamp.dt.hour*60+V.timestamp.dt.minute
   assert len(V)==241 and clock.iloc[30]==600
   one=float(V.close.iloc[30]);five=float(z[i,5,3]);assert grid[5]==600
   # 9:56–10:00; distinct one-minute tape compared to raw 5m OHLC/volume.
   w=V[(clock>595)&(clock<=600)];assert len(w)==5
   match.append(dict(code=c,date=dt,minute_close=one,five_close=five,delta=five-one,within_5m=bool(z[i,5,2]-.0001<=one<=z[i,5,1]+.0001),ohlc_diff=float(np.max(abs(np.array([w.open.iloc[0],w.high.max(),w.low.min(),w.close.iloc[-1]])-z[i,5,:4]))),volume_rel=abs(z[i,5,4]/w.volume.sum()-1) if w.volume.sum()>0 else np.nan))
  adjscale=float(D.adj.iloc[i]/D.close.iloc[i]);dt0=pd.Timestamp(dt);r3=z[i,5,3]*adjscale/F[c].adj.shift(3).loc[dt0]-1;r10=z[i,5,3]*adjscale/F[c].adj.shift(10).loc[dt0]-1
  signals.append(dict(code=c,date=dt,r3=r3,r10=r10,r3_low=z[i,5,2]*adjscale/F[c].adj.shift(3).loc[dt0]-1,r3_high=z[i,5,1]*adjscale/F[c].adj.shift(3).loc[dt0]-1,r10_low=z[i,5,2]*adjscale/F[c].adj.shift(10).loc[dt0]-1,r10_high=z[i,5,1]*adjscale/F[c].adj.shift(10).loc[dt0]-1,price=z[i,5,3],bar_volume=z[i,5,4],verified_minute=dt in L,true_1m_10am=float(L[dt].close.iloc[30]) if dt in L else float('nan')))
A=pd.DataFrame(daily);M=pd.DataFrame(match);S=pd.DataFrame(signals);A.to_csv(O/'daily_audit.csv',index=False);M.to_csv(O/'minute_overlap.csv',index=False);S.to_csv(O/'signals.csv',index=False)
G=A.groupby('code').agg(days=('date','size'),exact=('ohlc_maxerr',lambda x:int((x<1e-8).sum())),within_tick=('daily_match','sum'),max_delta=('ohlc_maxerr','max'),volume_within1pct=('volume_rel',lambda x:int((x<=.01).sum())),amount_within1pct=('amount_rel',lambda x:int((x<=.01).sum())),invalid_avg=('invalid_avg','sum')).reset_index()
H=M.groupby('code').agg(overlap=('date','size'),exact=('delta',lambda x:int((abs(x)<1e-9).sum())),within_tick=('delta',lambda x:int((abs(x)<=.00101).sum())),max_delta=('delta',lambda x:abs(x).max()),within_range=('within_5m','sum'),ohlc_exact=('ohlc_diff',lambda x:int((x<1e-8).sum())),volume_within1pct=('volume_rel',lambda x:int((x<=.01).sum()))).reset_index()
G.to_csv(O/'daily_summary.csv',index=False);H.to_csv(O/'overlap_summary.csv',index=False)
# Separate 5m clock starts at 2026-08-07 using native actual Aug6 ending clock.
N=pd.read_csv(R/'dot_pulse_capital_replay_20270102/50000/minutes.csv');last=N.iloc[-1];assert last.day=='2026-08-06'
clock=[]
for th in [.025,.026]:
 mode=last['mode'];left=int(last.left)
 for v in S[(S.code=='510300')&(S.date>last.day)].itertuples():
  if left>0:left-=1;act='carry'
  elif v.r10<-.04:mode='dip';left=11;act='dip'
  elif v.r3>th:mode='jump';left=2;act='jump'
  else:mode='cash';left=0;act='cash'
  clock.append(dict(date=v.date,threshold=th,mode=mode,left=left,action=act,r3=v.r3,r10=v.r10,source='actual 5m close; not 1m'))
C=pd.DataFrame(clock);C.to_csv(O/'clock.csv',index=False);print(G.to_string(index=False),flush=True);print(H.to_string(index=False),flush=True);print(S[(S.code=='510300')&S.date.isin(['2026-09-22','2026-10-08','2026-10-09','2026-10-27','2026-11-19','2026-12-31'])].round(6).to_string(index=False),flush=True);print(C[C.action.isin(['jump','dip'])].round(6).to_string(index=False),flush=True)
(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((P/'source_manifest.json').read_bytes()).hexdigest(),fund_days=len(A),minute_overlap=len(M),all_5m_bars=len(A)*48,exact_daily=int((A.ohlc_maxerr<1e-8).sum()),within_tick_daily=int(A.daily_match.sum()),actual_1m_identical=int((abs(M.delta)<1e-9).sum()),max_1m_5m_price_diff=float(abs(M.delta).max()),clock_entries=int(C.action.isin(['jump','dip']).sum())),indent=2))

