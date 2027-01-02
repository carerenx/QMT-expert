from pathlib import Path
import pandas as pd,numpy as np,json,sys,socket,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_original_pool_exclusion_2020_source_20270102';O.mkdir(exist_ok=True);(O/'raw').mkdir(exist_ok=True)
P=R/'dot_original_pool_historical_provenance_20270102';W=pd.read_csv(P/'excluded_rank_screen.csv',dtype={'excluded_code':str});T=W[(W.date<'2021-01-01')&W.above_fifth_proxy&~W.quote_known].copy();assert len(T)==5
A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();di={d:j for j,d in enumerate(D)};ci={c:j for j,c in enumerate(C)}
pr=dict(scope='Repair five 2020 potential excluded stock signal dates whose independent actual minute daily high-low/amount quality was insufficient. Same pre-frozen score candidates, original date/hold, actual BaoStock public raw 5m without synthetic 1m, single normal request each interval, stop on failure/denial, no retries. Compare actual day OHLC/amount/vol/ST/preclose and 10am price/volume eligibility. Do not assert original exact order at 2020-02-07 (prior order proxy nonmonotone). No selection based on outcomes.')
(O/'protocol.json').write_text(json.dumps(pr,indent=2));T.to_csv(O/'frozen_requests.csv',index=False)
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(45);import baostock as bs
class EOFCheckedSocket(socket.socket):
 def recv(self,*a,**k):
  z=super().recv(*a,**k)
  if not z:raise ConnectionError('public source closed socket')
  return z
socket.socket=EOFCheckedSocket
fields='date,time,code,open,high,low,close,volume,amount,adjustflag';grid=np.r_[575:691:5,785:901:5];manifest=[];fail=[];rows=[];summary=[]
L=bs.login();assert L.error_code=='0'
try:
 for z in T.itertuples():
  sym=('sz.' if z.excluded_code.startswith('00') else 'sh.')+z.excluded_code;j=di[z.date];h=12 if z.mode=='dip' else 3;days=D[j:j+h+6];k=ci[sym]
  p=O/'raw'/(sym+'_'+z.date+'.csv')
  try:
   q=bs.query_history_k_data_plus(sym,fields,start_date=z.date,end_date=days[-1],frequency='5',adjustflag='3');ls=[]
   while q.error_code=='0' and q.next():ls.append(q.get_row_data())
   assert q.error_code=='0';V=pd.DataFrame(ls,columns=q.fields if len(q.fields) else fields.split(','));V.to_csv(p,index=False);manifest.append(dict(symbol=sym,date=z.date,last=days[-1],rows=len(V),file=p.name,sha=hashlib.sha256(p.read_bytes()).hexdigest()))
   valid=[]
   for d in days:
    i=di[d];v=V[V.date==d];ok=False;px=vol=pe=ve=ae=np.nan;st=int(A['st'][i,k])==0;active=int(A['trade'][i,k])==1
    if len(v)==48 and np.array_equal(v.time.str[8:10].astype(int)*60+v.time.str[10:12].astype(int),grid):
     x=v[['open','high','low','close','volume','amount']].to_numpy(float);actual=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);refd=np.array([A[n][i,k] for n in ['open','high','low','close']]);pe=float(abs(actual-refd).max());ve=abs(x[:,4].sum()/A['volume'][i,k]-1);ae=abs(x[:,5].sum()/A['amount'][i,k]-1);ok=active and st and pe<=.0051 and ve<=.01 and ae<=.01
     px=x[5,3];vol=x[5,4]
    valid.append(bool(ok));rows.append(dict(event=z.date,code=z.excluded_code,date=d,quality=bool(ok),price_error=pe,volume_error=ve,amount_error=ae,signal_price=px if d==z.date else np.nan,signal_volume=vol if d==z.date else np.nan,ref=A['preclose'][i,k],active=active,nonst=st))
   x=rows[-len(days)];sig=bool(x['quality'] and 3<x['signal_price']<90 and x['signal_volume']>0 and abs(x['signal_price']/x['ref']-1)<.093)
   summary.append(dict(date=z.date,code=z.excluded_code,mode=z.mode,signal_eligible=sig,signal_verified=x['quality'],signal_price=x['signal_price'],quote_volume=x['signal_volume'],strict_scheduled=all(valid[:h+1]),strict_all=all(valid),original_rank_monotone=z.original_order_monotone))
   print(z.date,sym,len(V),sum(valid),sig,flush=True);time.sleep(2)
  except Exception as e:fail.append(dict(symbol=sym,date=z.date,error=repr(e)));print('STOP',repr(e),flush=True);break
finally:bs.logout()
pd.DataFrame(rows).to_csv(O/'daily_audit.csv',index=False);pd.DataFrame(summary).to_csv(O/'summary.csv',index=False);(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));(O/'result.json').write_text(json.dumps(dict(requests=len(T),responses=len(manifest),failures=fail,strict_signal=sum(x['signal_verified'] for x in summary),eligible_signal=sum(x['signal_eligible'] for x in summary),strict_scheduled=sum(x['strict_scheduled'] for x in summary)),indent=2))
