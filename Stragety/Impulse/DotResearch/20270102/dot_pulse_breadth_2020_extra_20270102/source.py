from pathlib import Path
import pandas as pd,numpy as np,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_breadth_2020_extra_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
f=R/'v64/data';d=pd.DatetimeIndex(pd.read_csv(f/'calendar.csv',parse_dates=['date']).date);p=pq.read_table(f/'510300.pq',columns=['close']).to_pandas().close.to_numpy().reshape(-1,241);A=pd.read_csv(f/'actions.csv',dtype={'code':str});ca=np.zeros(len(d));sp=np.ones(len(d))
for x in A[A.code=='510300'].itertuples():j=d.get_loc(x.date);ca[j]=x.cash;sp[j]=x.split
ref=(np.r_[p[0,-1],p[:-1,-1]]-ca)/sp;adj=np.cumprod(p[:,-1]/ref);ten=np.r_[adj[0],adj[:-1]]/ref*p[:,30];r10=ten/pd.Series(adj).shift(10).to_numpy()-1;r3=ten/pd.Series(adj).shift(3).to_numpy()-1;lock=-1;out=[]
for j in range(20,len(d)-23):
 if d[j]>=pd.Timestamp('2021-01-01'):break
 if j<lock:continue
 kind='dip' if r10[j]<-.04 else 'jump' if r3[j]>.025 else None
 if not kind:continue
 hold=12 if kind=='dip' else 3;lock=j+hold+1;out.append(dict(start=d[j].strftime('%Y%m%d'),prior=str(d[j-1].date()),mode=kind,expected=d[j+hold].strftime('%Y%m%d'),r10=float(r10[j]),r3=float(r3[j]),confirmed=bool(adj[j+2]/ten[j]-1>1e-12) if kind=='dip' else False))
E=pd.DataFrame(out);E.to_csv(O/'events.csv',index=False);assert len(E)==16 and sum(E['mode']=='dip')==4
B=R/'dot_baostock_status_20270102';M=R/'dot_baostock_monthly_valuation_20270102';sys.path.insert(0,str(B/'lib'));socket.setdefaulttimeout(55);import baostock as bs
files=[];errors=[]
for j,dd in enumerate(sorted(E.prior.unique())):
 p=raw/(dd+'.csv');cached=M/'raw'/p.name
 if not p.exists() and cached.exists():p.write_bytes(cached.read_bytes())
 if not p.exists():
  good=False
  for att in range(2):
   try:
    lg=bs.login();assert lg.error_code=='0';r=bs.query_daily_history_k_AStock(date=dd);rows=[]
    while r.error_code=='0' and r.next():rows.append(r.get_row_data())
    assert r.error_code=='0' and len(rows)>=3000;Q=pd.DataFrame(rows,columns=r.fields);assert Q.date.nunique()==1 and Q.date.iloc[0]==dd and not Q.code.duplicated().any();Q.to_csv(p,index=False);good=True;break
   except Exception as e:errors.append(dict(date=dd,error=str(e)));time.sleep(10)
   finally:
    try:bs.logout()
    except Exception:pass
  if not good:continue
  time.sleep(1.3)
 Q=pd.read_csv(p,dtype={'code':str});files.append(dict(date=dd,rows=len(Q),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()));(O/'source_manifest.json').write_text(json.dumps(dict(files=files,errors=errors,events=len(E)),indent=2))
 if (j+1)%4==0:print('extra actual status',j+1,len(E),flush=True)
print('finished',len(files),len(E),flush=True)

