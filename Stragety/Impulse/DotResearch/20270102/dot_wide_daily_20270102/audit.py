from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_wide_daily_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((O/'source.json').read_text());cols=['instrument','date','open','close','high','low','preclose','amount','volume','factor','hfq_open','hfq_close','tradestatus','is_st','list_state','raw_valid','adjustment_valid','historical_pit_certified']
stats=[];ready={}
for x in sorted(meta['files'],key=lambda x:x['path']):
 p=O/Path(x['path']).name
 if not p.exists():continue
 assert p.stat().st_size==x['size'] and hashlib.sha256(p.read_bytes()).hexdigest()==x['lfs']['oid']
 Q=pq.ParquetFile(p).read(columns=cols).to_pandas();Q.date=pd.to_datetime(Q.date)
 assert not Q.duplicated(['instrument','date']).any() and not Q.historical_pit_certified.any()
 raw=Q.raw_valid;adj=Q.adjustment_valid;valid=raw&adj&(Q.tradestatus=='1')&(Q.is_st=='0')&(Q.list_state=='LISTED')
 q=Q[raw&(Q.tradestatus=='1')];aq=Q[adj&(Q.tradestatus=='1')]
 # validation tolerances, no silent fix or imputing data.
 errors=int(((q.high<q[['low','open','close']].max(axis=1)-1e-8)|(q.low>q[['open','close']].min(axis=1)+1e-8)|(q.close<=0)|(q.volume<0)|(q.amount<0)).sum())
 assert errors==0,(p,errors)
 factor_error=float(np.nanmax(abs(aq.hfq_close-aq.close*aq.factor)))
 stats.append(dict(file=p.name,rows=len(Q),securities=Q.instrument.nunique(),dates=Q.date.nunique(),first=str(Q.date.min().date()),last=str(Q.date.max().date()),raw_valid=int(raw.sum()),adjustment_valid=int(adj.sum()),tradable_nonst=int(valid.sum()),st=int((Q.is_st=='1').sum()),suspended=int((Q.tradestatus=='0').sum()),pre_ipo=int((Q.list_state=='PRE_IPO').sum()),delisted=int((Q.list_state=='DELISTED').sum()),ohlc_errors=errors,factor_error=factor_error))
 ready[p.stem[-4:]]=Q
 print(stats[-1],flush=True)
pd.DataFrame(stats).to_csv(O/'dataset_audit.csv',index=False)
if '2026' not in ready:print('2026 not ready; defer comparison',flush=True);raise SystemExit(0)
Q=ready['2026'];Q=Q[Q.date<='2026-08-06'].copy()
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
out=[];day_rows=[]
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date)
for group,path,n in folders:
 f=R/path;au=pd.read_csv(f/'audit.csv',dtype={'code':str});codes=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(codes)==n
 # deterministic hash sample selected before matching outcomes, 10 per pool
 cs=sorted(codes,key=lambda c:hashlib.sha256(('dot_daily_audit/'+group+'/'+c).encode()).hexdigest())[:10]
 actions=pd.read_csv(f/'actions.csv',dtype={'code':str});actions.date=pd.to_datetime(actions.date)
 for c in cs:
  T=pq.ParquetFile(f/(c+'.pq')).read(columns=['timestamp','close']).to_pandas();assert len(T)==len(days)*241
  cl=T.close.to_numpy().reshape(-1,241)[:,-1].round(2);ca=np.zeros(len(days));sp=np.ones(len(days))
  for a in actions[actions.code==c].itertuples():
   j=days.get_loc(a.date);ca[j]=a.cash;sp[j]=a.split
  ref=(np.r_[cl[0],cl[:-1]]-ca)/sp
  if c=='000728':ref[days.get_loc('2020-10-22')]=9.36
  if c=='600179':ref[days.get_loc('2020-12-07')]=5.09
  W=pd.DataFrame(dict(date=days,close_min=cl,ret_min=cl/ref-1))
  instr=('sh.' if c.startswith('6') else 'sz.')+c;Z=Q[Q.instrument==instr].sort_values('date').copy();Z['ret_wide']=Z.hfq_close.pct_change(fill_method=None)
  Z=Z[Z.raw_valid&Z.adjustment_valid&(Z.tradestatus=='1')]
  J=W.merge(Z,on='date',validate='one_to_one');J=J[np.isfinite(J.ret_wide)]
  if J.empty:
   out.append(dict(group=group,code=c,n=0,raw_exact=0,ret_1bp=0,ret_10bp=0,ret_mean=np.nan,maxdiff=np.nan));continue
  J['raw_diff']=abs(J.close-J.close_min);J['return_diff']=abs(J.ret_wide-J.ret_min)
  out.append(dict(group=group,code=c,n=len(J),raw_exact=int((J.raw_diff<.005).sum()),ret_1bp=int((J.return_diff<.0001).sum()),ret_10bp=int((J.return_diff<.001).sum()),ret_mean=J.return_diff.mean(),maxdiff=J.return_diff.max()))
  # Store only aggregate mismatch metrics; daily raw and exact per-symbol price data remain local.
 print(group,len(out),flush=True)
A=pd.DataFrame(out);A.to_csv(O/'crosscheck_summary.csv',index=False)
print(A.groupby('group')[['n','raw_exact','ret_1bp','ret_10bp']].sum().to_string(),flush=True)
(O/'crosscheck_result.json').write_text(json.dumps(dict(stocks=len(A),overlap=int(A.n.sum()),raw_exact=int(A.raw_exact.sum()),ret_1bp=int(A.ret_1bp.sum()),ret_10bp=int(A.ret_10bp.sum()),missing=int((A.n==0).sum())),indent=2),encoding='utf8')
