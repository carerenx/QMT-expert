from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_late_15m_proxy_20270102';O.mkdir(exist_ok=True);P=R/'dot_sina_15m_source_20270102/raw/sh510300.json';j=json.loads(P.read_text());body=j['body'].encode();assert hashlib.sha256(body).hexdigest()==j['sha256']
T=pd.DataFrame(json.loads(body));T['time']=pd.to_datetime(T.day);T['date']=T.time.dt.normalize();T['clock']=T.time.dt.strftime('%H:%M');T=T.groupby('date').filter(lambda x:len(x)==16).copy();T[['open','high','low','close','volume']]=T[['open','high','low','close','volume']].astype(float);d=pd.DatetimeIndex(sorted(T.date.unique()));assert len(d)==123;X=T[T.clock=='10:00'].set_index('date').reindex(d);assert len(X)==123 and X.close.notna().all()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F']['510300'];q=F.reindex(d);OH=T.groupby('date').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum')).reindex(d)
assert np.max(abs(OH.close-q.close))<.0011
factor=q.adj/q.close;den=F.adj.shift(3).reindex(d);den10=F.adj.shift(10).reindex(d);short=X.close*factor/den-1;long=X.close*factor/den10-1
lo=X.low*factor/den-1;hi=X.high*factor/den-1;lo10=X.low*factor/den10-1;hi10=X.high*factor/den10-1
# Same ETF cash-clock, but 15m-price observation is a separate execution hypothesis not original native exact 10:00.
initial={('cash',0)}|{('dip',k) for k in range(12)}|{('jump',k) for k in range(3)}
S={th:set(initial) for th in [.025,.026]};rows=[]
for i,dt in enumerate(d):
 for th,states in S.items():
  new=set();acts=set()
  for mode,left in states:
   if left>0:out=(mode,left-1);a='carry'
   elif long.iloc[i]<-.04:out=('dip',11);a='dip'
   elif short.iloc[i]>th:out=('jump',2);a='jump'
   else:out=('cash',0);a='cash'
   new.add(out);acts.add(a)
  rows.append(dict(date=str(dt.date()),threshold=th,short=short.iloc[i],long=long.iloc[i],r3_lo=lo.iloc[i],r3_hi=hi.iloc[i],r10_lo=lo10.iloc[i],r10_hi=hi10.iloc[i],raw_jump=bool(short.iloc[i]>th and long.iloc[i]>=-.04),possible_actions=' '.join(sorted(acts)),certain_jump=acts=={'jump'},unique_state=len(new)==1))
  S[th]=new
Z=pd.DataFrame(rows);Z.to_csv(O/'clock_aggregate.csv',index=False)
# Actual one-minute source before Aug6 and Oct20-Dec31, not invented.
sys=ns['sys'];import pyarrow.parquet as pq
t=pq.ParquetFile(R/'dot_etf_expansion_20270102/510300.parquet').read(columns=['timestamp','close']).to_pandas();t=t[t.timestamp.dt.strftime('%H:%M')=='10:00'].set_index(t[t.timestamp.dt.strftime('%H:%M')=='10:00'].timestamp.dt.normalize()).close
A=np.load(R/'dot_ths_native_late_minute_20270102/native_bars.npz');late=pd.Series(A['bars'][:,30,0,3],index=pd.to_datetime(A['dates']));Y=pd.concat([t,late]);assert Y.index.is_unique;both=X.join(Y.rename('actual1m'),how='inner');both['difference']=both.close-both.actual1m;both['in_15m_range']=(both.actual1m>=both.low-.0001)&(both.actual1m<=both.high+.0001);both.to_csv(O/'overlap.csv')
piv=Z.pivot(index='date',columns='threshold',values='possible_actions');D=piv[piv[.025]!=piv[.026]].copy();print('changes',D.to_string(),flush=True);print('gap low boundary',Z[(Z.threshold==.025)&(Z.date>'2026-08-06')&(Z.date<'2026-10-20')&(Z.r3_lo<=.026)&(Z.r3_hi>.025)&(Z.r10_hi>=-.04)].to_string(index=False),flush=True)
print('actual 1m overlap',len(both),'exact',int((abs(both.difference)<1e-9).sum()),'max',both.difference.abs().max(),'within bar range',int(both.in_15m_range.sum()),flush=True)
(O/'result.json').write_text(json.dumps(dict(dates=len(d),date_first=str(d[0].date()),date_last=str(d[-1].date()),overlap=len(both),exact=int((abs(both.difference)<1e-9).sum()),max_abs=float(both.difference.abs().max()),within_15m_range=int(both.in_15m_range.sum()),clock_changes=len(D),gap_possible_boundary=int(((Z.threshold==.025)&(Z.date>'2026-08-06')&(Z.date<'2026-10-20')&(Z.r3_lo<=.026)&(Z.r3_hi>.025)&(Z.r10_hi>=-.04)).sum()),source_sha=j['sha256']),indent=2))

