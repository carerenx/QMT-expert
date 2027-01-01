from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_new_december_20270102';P=R/'dot_late_daily_probe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=pq.read_table(R/'dot_wide_daily_20270102'/'historical_daily_2026.parquet',columns=['instrument','date','open','close','raw_valid']).to_pandas();A.date=pd.to_datetime(A.date);A=A[A.date>='2026-11-16']
B=pq.read_table(P/'shared_close.parquet').to_pandas();B.date=pd.to_datetime(B.date);B=B[B['product']=='STOCK'];B['presnapshot']=pd.to_datetime(B.source_observed_at,utc=True).dt.tz_convert('Asia/Shanghai')
# Source data observed after exchange close and before next local morning; this is timestamp audit only.
observed=B.presnapshot.dt.tz_localize(None)
obs_not_same=int((observed.dt.normalize()!=B.date).sum());obs_before_close=int((observed<B.date+pd.Timedelta(hours=15)).sum());D0=sorted(B.date.unique());obs_late=sum(int((observed[B.date==x]>=D0[i+1]+pd.Timedelta(hours=9,minutes=30)).sum()) for i,x in enumerate(D0[:-1]))
Q=pd.read_csv(O/'plans.csv');F=json.loads((O/'fetch_manifest.json').read_text());valid={};aud=[];DATES=pd.DatetimeIndex(sorted(B.date.unique()))
for row in F:
 c=row['code']
 if 'rows' not in row:aud.append(dict(code=c,approved=False,reason='fetch failed',shared_pairs=0,shared_exact=0,formal_pairs=0,formal_open_exact=0));continue
 p=O/'raw_tx'/(c.replace('.','')+'.json');b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==row['sha256']
 t=b.decode();x=json.loads(t[t.index('{'):].rstrip(';\r\n '));z=x['data'][c.replace('.','')]['day'];V=pd.DataFrame([[r[0],float(r[1]),float(r[2]),float(r[5])] for r in z],columns=['date','tx_open','tx_close','tx_vol_lot']);V.date=pd.to_datetime(V.date);assert not V.date.duplicated().any()
 S=B[B.instrument==c];J=S[S.raw_valid].merge(V,on='date');E=A[(A.instrument==c)&A.raw_valid].merge(V,on='date')
 ne=int(np.isclose(J.raw_close,J.tx_close,atol=.000001,rtol=0).sum());oe=int(np.isclose(E.open,E.tx_open,atol=.000001,rtol=0).sum());ce=int(np.isclose(E.close,E.tx_close,atol=.000001,rtol=0).sum())
 approved=len(J)>=5 and ne==len(J) and len(E)>=3 and oe==len(E) and ce==len(E)
 aud.append(dict(code=c,approved=approved,reason='verified' if approved else 'source mismatch/insufficient overlap',shared_pairs=len(J),shared_exact=ne,formal_pairs=len(E),formal_open_exact=oe,formal_close_exact=ce))
 if approved:valid[c]=S.merge(V,on='date',how='left').set_index('date').reindex(DATES)
AU=pd.DataFrame(aud);AU.to_csv(O/'source_audit_local.csv',index=False)
def check(T,day,side):
 i=DATES.get_loc(day);v=T.loc[day]
 if v.list_state!='LISTED' or v.tradestatus=='0':return 'blocked',None
 if not v.raw_valid or not v.adjusted_valid or v.tradestatus!='1' or not np.isfinite(v.tx_open) or v.tx_open<=0 or not (v.factor>0):return 'unknown',None
 if side=='buy' and v.is_st!='0':return 'blocked',None
 if i==0:return 'unknown',None
 prev=T.iloc[i-1];ref=prev.hfq_close/v.factor if prev.adjusted_valid and np.isfinite(prev.hfq_close) else np.nan
 if not np.isfinite(ref) or ref<=0:return 'unknown',None
 band=.093 if v.is_st=='0' else .047
 if v.tx_open/ref-1>=band or v.tx_open/ref-1<=-band:return 'blocked',None
 return 'ok',float(v.tx_open*v.factor)
rows=[]
for v in Q.itertuples():
 z=v._asdict();z.update(known=False,filled=False,settled=False,reason='unverified quote',net=np.nan)
 T=valid.get(v.instrument)
 if T is not None:
  e=pd.Timestamp(v.entry);x=pd.Timestamp(v.exit);stat,price=check(T,e,'buy')
  if stat=='blocked':z.update(known=True,reason='blocked entry',net=0.)
  elif stat=='ok':
   z['filled']=True;last=min(len(DATES)-1,DATES.get_loc(x)+5);end=None
   for i in range(DATES.get_loc(x),last+1):
    stat,p=check(T,DATES[i],'sell')
    if stat=='ok':end=p;z.update(known=True,settled=True,reason='settled',exit_actual=str(DATES[i].date()),net=p/price-1-.006);break
   if end is None:
    marks=T.iloc[DATES.get_loc(e):last+1];marks=marks[marks.adjusted_valid&np.isfinite(marks.hfq_close)&(marks.hfq_close>0)]
    if len(marks):z.update(known=True,settled=False,reason='mark not settled',net=float(marks.hfq_close.iloc[-1]/price-1-.006))
 rows.append(z)
Z=pd.DataFrame(rows);Z.to_csv(O/'labels_local.csv',index=False)
groups=[]
for (h,clock,day,g,state,arm),V in Z.groupby(['h','clock','signal','group','state','arm']):
 groups.append(dict(h=h,clock=clock,signal=day,group=g,state=state,arm=arm,n=len(V),verified=int(V.known.sum()),filled=int(V.filled.sum()),settled=int(V.settled.sum()),unsettled=int((V.filled&V.known&~V.settled).sum()),net=float(V.net.mean()) if V.known.all() else np.nan,close_proxy=float(V.close_proxy.mean()) if V.close_proxy.notna().all() else np.nan,etf=V.etf_open.iloc[0]))
W=pd.DataFrame(groups);W.to_csv(O/'group_aggregate.csv',index=False)
dated=[]
for (h,clock,day,state,arm),V in W.groupby(['h','clock','signal','state','arm']):
 U=V[V.net.notna()];dated.append(dict(h=h,clock=clock,date=day,state=state,arm=arm,groups=len(V),fully_verified_groups=len(U),seats=int(V.n.sum()),verified=int(V.verified.sum()),filled=int(V.filled.sum()),settled=int(V.settled.sum()),unsettled=int(V.unsettled.sum()),net=U.net.mean(),alpha=(U.net-U.etf).mean(),close_proxy=V.close_proxy.mean(),etf=V.etf.mean()))
S=pd.DataFrame(dated);S.to_csv(O/'date_summary.csv',index=False)
pivot=W.pivot(index=['h','clock','signal','group','state'],columns='arm',values='net');pd2=[]
for k,U in pivot.groupby(level=['h','clock','signal','state']):
 for a,b in [('low_winner','high_winner'),('high_loser','high_winner'),('lowvol','low_winner')]:
  v=(U[a]-U[b]).dropna();pd2.append(dict(h=k[0],clock=k[1],date=k[2],state=k[3],spread=a+'-'+b,groups=len(v),net_diff=v.mean()))
pd.DataFrame(pd2).to_csv(O/'paired_summary.csv',index=False)
res=dict(requested=len(F),downloaded=sum('rows' in r for r in F),source_approved=int(AU.approved.sum()),shared_pairs=int(AU.shared_pairs.sum()),shared_exact=int(AU.shared_exact.sum()),formal_pairs=int(AU.formal_pairs.sum()),formal_open_exact=int(AU.formal_open_exact.sum()),observed_not_same_local_date=obs_not_same,observed_before_close=obs_before_close,observed_after_next_open=obs_late,planned=len(Z),verified=int(Z.known.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum()),unsettled=int((Z.filled&Z.known&~Z.settled).sum()))
(O/'audit_summary.json').write_text(json.dumps(res,indent=2));print(res);print(S.to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(pd2).to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
