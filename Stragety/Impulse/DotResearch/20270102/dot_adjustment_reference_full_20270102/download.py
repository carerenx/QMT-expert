from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,socket,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adjustment_reference_full_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);prev=R/'dot_adjustment_reference_audit_20270102'
T=pd.read_csv(R/'dot_all_monthly_universe_20270102'/'adjustment_disagreement_local.csv');assert len(T)==898;T['scope']=np.where(T['diff']>.05,'large','small_all');sys.path.insert(0,str(R/'dot_baostock_status_20270102'/'lib'));socket.setdefaulttimeout(50);import baostock as bs
items=T.sort_values(['date','instrument']);fields=['date','code','open','high','low','close','preclose','tradestatus','isST'];cache=[R/'dot_baostock_monthly_valuation_20270102'/'raw',R/'dot_baostock_status_20270102'/'raw',R/'dot_pulse_actual_breadth_source_20270102'/'raw',R/'dot_v193_breadth_extra_20270102'/'raw',R/'dot_native_jump_breadth_source_20270102'/'raw',R/'dot_pulse_breadth_2020_extra_20270102'/'raw'];manifest=[];logged=False;requests=0
try:
 for i,z in enumerate(items.itertuples()):
  c=z.instrument;dd=z.date;p=raw/(c.replace('.','_')+'_'+dd+'.csv');kind='single';orig=prev/'raw'/p.name
  if not p.exists() and orig.exists():p.write_bytes(orig.read_bytes());kind='prior_verified'
  if not p.exists():
   for f in cache:
    file=f/(dd+'.csv')
    if file.exists():
     Q=pd.read_csv(file,dtype=str);Q=Q[Q.code==c]
     if len(Q)==1 and all(x in Q for x in fields):Q[fields].to_csv(p,index=False);kind='cached_full_day';break
  if not p.exists():
   if not logged:
    lg=bs.login();assert lg.error_code=='0';logged=True
   r=bs.query_history_k_data_plus(c,','.join(fields),start_date=dd,end_date=dd,frequency='d',adjustflag='3');rows=[]
   while r.error_code=='0' and r.next():rows.append(r.get_row_data())
   if r.error_code!='0':raise RuntimeError((c,dd,r.error_code,r.error_msg))
   pd.DataFrame(rows,columns=r.fields).to_csv(p,index=False);requests+=1;time.sleep(.4)
  D=pd.read_csv(p,dtype=str);assert len(D)<=1
  if len(D):assert D.date.iloc[0]==dd and D.code.iloc[0]==c
  manifest.append(dict(code=c,date=dd,scope=z.scope,kind=kind,rows=len(D),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size))
  if (i+1)%50==0:
   (O/'source_manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('actual records',i+1,len(T),'requests',requests,flush=True)
finally:
 if logged:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));T[['instrument','date','new_return','old_return','diff','scope']].to_csv(O/'selection.csv',index=False);print('complete',len(T),'new requests',requests,flush=True)

