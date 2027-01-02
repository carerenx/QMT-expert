from pathlib import Path
import pandas as pd,numpy as np,sys,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_constituent_action_audit_20270102';O.mkdir(exist_ok=True);P=R/'dot_historical_constituent_true_5m_source_20270102';U=R/'dot_full_daily_actual_market_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(U/'official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};close=A['close'];ref=A['preclose'];trade=A['trade']
G=pq.read_table(R/'dot_tdx_gbbq_20270102/gbbq_latest.parquet').to_pandas();G=G[(G.category==1)&G.market.isin([0,1])];G['date']=pd.to_datetime(G.datetime.astype(str),format='%Y%m%d',errors='coerce').dt.strftime('%Y-%m-%d');G['symbol']=np.where(G.market==1,'sh.','sz.')+G.code.astype(str).str.zfill(6)
N=pd.read_csv(R/'v64/data/actions.csv',dtype=str);N=N.rename(columns={'cash':'native_cash','split':'native_split','payment':'native_payment'});N=N[['code','date','native_cash','native_split','native_payment']]
path=P/'frozen_targets.csv' if (P/'frozen_targets.csv').exists() else P/'targets_partial.csv'
for _ in range(3):
 try:T=pd.read_csv(path);break
 except (pd.errors.EmptyDataError,FileNotFoundError):pass
assert len(T)>0
rows=[]
for t in T.itertuples():
 j=di[t.date]
 for c0 in t.picks.split():
  c=('sh.' if c0.startswith('6') else 'sz.')+c0;k=ci[c]
  for i in range(j+1,min(j+t.hold+6,len(D))):
   if np.isfinite(ref[i,k]) and np.isfinite(close[i-1,k]) and abs(ref[i,k]-close[i-1,k])>.0051:
    rows.append(dict(event=t.date,mode=t.mode,group=t.group,code=c0,symbol=c,action_date=D[i],prior_close=float(close[i-1,k]),reference=float(ref[i,k]),gap=float(close[i-1,k]-ref[i,k]),trade=int(trade[i,k])))
Q=pd.DataFrame(rows,columns=['event','mode','group','code','symbol','action_date','prior_close','reference','gap','trade']);Q.to_csv(O/'potential_actions.csv',index=False)
if len(Q):
 U0=Q.groupby(['code','symbol','action_date','prior_close','reference','gap','trade']).size().rename('target_paths').reset_index().rename(columns={'action_date':'date'});Z=U0.merge(G,on=['symbol','date'],how='left',suffixes=('','_gbbq')).merge(N,on=['code','date'],how='left',validate='many_to_one');Z.to_csv(O/'unique_actions.csv',index=False)
else:Z=Q.copy();Z.to_csv(O/'unique_actions.csv',index=False)
(O/'progress.json').write_text(json.dumps(dict(frozen_groups=len(T),potential_rows=len(Q),unique_actions=len(Z),target_sha=hashlib.sha256(path.read_bytes()).hexdigest()),indent=2));print(Z.to_string(index=False),flush=True)

