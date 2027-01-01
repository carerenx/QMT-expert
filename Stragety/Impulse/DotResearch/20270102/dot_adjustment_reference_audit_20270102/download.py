from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,socket,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adjustment_reference_audit_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True)
A=pd.read_csv(R/'dot_all_monthly_universe_20270102'/'adjustment_disagreement_local.csv');large=A[A['diff']>.05];assert len(large)==33
# Additional deterministic, untuned stratified smaller mismatches for broader quality, separate from large cases.
small=A[(A['diff']<=.05)].copy();small['hash']=[hashlib.sha256((c+'/'+d).encode()).hexdigest() for c,d in zip(small.instrument,small.date)]
small['year']=small.date.str[:4];sample=small.sort_values('hash').groupby('year',group_keys=False).head(12);T=pd.concat([large.assign(scope='large'),sample.assign(scope='small_stratified')]).sort_values(['date','instrument'])
sys.path.insert(0,str(R/'dot_baostock_status_20270102'/'lib'));socket.setdefaulttimeout(50);import baostock as bs
manifest=[];cache=[R/'dot_baostock_monthly_valuation_20270102'/'raw',R/'dot_baostock_status_20270102'/'raw',R/'dot_pulse_actual_breadth_source_20270102'/'raw',R/'dot_v193_breadth_extra_20270102'/'raw',R/'dot_native_jump_breadth_source_20270102'/'raw',R/'dot_pulse_breadth_2020_extra_20270102'/'raw']
logged=False
try:
 for i,z in enumerate(T.itertuples()):
  c=z.instrument;dd=z.date;p=raw/(c.replace('.','_')+'_'+dd+'.csv');kind='single'
  if not p.exists():
   for f in cache:
    q=f/(dd+'.csv')
    if q.exists():
     D=pd.read_csv(q,dtype=str);D=D[D.code==c]
     if len(D)==1 and all(x in D for x in ['date','code','open','high','low','close','preclose','tradestatus','isST']):
      D[['date','code','open','high','low','close','preclose','tradestatus','isST']].to_csv(p,index=False);kind='actual_cached_date';break
  if not p.exists():
   if not logged:
    lg=bs.login();assert lg.error_code=='0';logged=True
   r=bs.query_history_k_data_plus(c,'date,code,open,high,low,close,preclose,tradestatus,isST',start_date=dd,end_date=dd,frequency='d',adjustflag='3');rows=[]
   while r.error_code=='0' and r.next():rows.append(r.get_row_data())
   if r.error_code!='0':raise RuntimeError((c,dd,r.error_code,r.error_msg))
   D=pd.DataFrame(rows,columns=r.fields);D.to_csv(p,index=False);time.sleep(.3)
  D=pd.read_csv(p,dtype=str);assert len(D)<=1
  if len(D):assert D.date.iloc[0]==dd and D.code.iloc[0]==c
  manifest.append(dict(code=c,date=dd,scope=z.scope,kind=kind,rows=len(D),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  if (i+1)%10==0:print('verified records',i+1,len(T),flush=True)
finally:
 if logged:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));T[['instrument','date','new_return','old_return','diff','scope']].to_csv(O/'selection.csv',index=False);print('total',len(T),flush=True)

