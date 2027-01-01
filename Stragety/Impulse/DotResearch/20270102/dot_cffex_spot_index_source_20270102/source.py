from pathlib import Path
import pandas as pd,numpy as np,sys,socket,zipfile,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_spot_index_source_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(R/'dot_baostock_status_20270102'/'lib'));socket.setdefaulttimeout(55);import baostock as bs
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));codes=['000300','000905','000016','000852'];typ=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')]);out=[];metrics=[];logged=False
try:
 lg=bs.login();assert lg.error_code=='0';logged=True
 for code in codes:
  p=O/(code+'.csv')
  if not p.exists():
   q=bs.query_history_k_data_plus('sh.'+code,'date,code,open,high,low,close,preclose,volume,amount,pctChg',start_date='2020-01-02',end_date='2026-12-31',frequency='d',adjustflag='3');rows=[]
   while q.error_code=='0' and q.next():rows.append(q.get_row_data())
   assert q.error_code=='0' and len(rows)>=1600,(code,q.error_code,q.error_msg,len(rows));pd.DataFrame(rows,columns=q.fields).to_csv(p,index=False);time.sleep(1.3)
  X=pd.read_csv(p,dtype={'code':str});X.date=pd.to_datetime(X.date);assert not X.date.duplicated().any() and X.code.eq('sh.'+code).all()
  with zipfile.ZipFile(R/'dot_tdx_daily_20270102'/'hsjday.zip') as zip:
   b=zip.read('sh/lday/sh'+code+'.day')
  A=np.frombuffer(b,typ);A=pd.DataFrame({k:A[k] for k in A.dtype.names});A=A[(A.date>=20200102)&(A.date<=20261231)];A.date=pd.to_datetime(A.date.astype(str),format='%Y%m%d');A[['open','high','low','close']]=A[['open','high','low','close']]/100;J=X.merge(A,on='date',suffixes=('_bao','_tdx'),validate='one_to_one')
  assert len(J)>=1600;delta=abs(J[['open_bao','high_bao','low_bao','close_bao']].to_numpy()-J[['open_tdx','high_tdx','low_tdx','close_tdx']].to_numpy())
  metrics.append(dict(code=code,actual=len(X),raw=len(A),overlap=len(J),ohlc_exact=int((delta.max(1)<.0051).sum()),close_exact=int((delta[:,3]<.0051).sum()),max_close_diff=float(delta[:,3].max()),provider_sha=hashlib.sha256(p.read_bytes()).hexdigest(),tdx_member_sha=hashlib.sha256(b).hexdigest()))
  X['index']=code;out.append(X)
finally:
 if logged:bs.logout()
S=pd.DataFrame(metrics);S.to_csv(O/'audit.csv',index=False);pd.concat(out,ignore_index=True).to_csv(O/'spot_daily.csv',index=False);(O/'result.json').write_text(json.dumps(dict(codes=len(codes),provider_rows=sum(len(x) for x in out),same_dates=int(S.overlap.sum()),source='actual public index data and independent TDX raw index day files'),indent=2));print(S.to_string(index=False),flush=True)

