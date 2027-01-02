from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_index_constituent_audit_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_source_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='public historical index membership snapshots, exact update and query dates from source. Verify cardinality, distinct constituents, no future updates, changes vs previous snapshot and current survivor membership; only prior monthly snapshot can be used for each decision, no interpolation or current-membership backfill. Use actual historical reference returns/trade/ST from full market. Index actual provider history is not independently official exchange-certified. One 2021-09-30 ZZ500 snapshot has 499 observed names: preserve actual list, do not invent missing member; omit all dates using this incomplete snapshot from strategy breadth comparison. Compare index internal breadth versus full and latest-membership hindsight diagnostic (not trade).')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
meta=json.loads((P/'result.json').read_text());assert meta['valid']==260 and meta['snapshots']==261,meta
M=pd.read_csv(P/'membership.csv',dtype=str);assert len(M)==meta['rows'];A=np.load(U/'official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};idx=['sz50','hs300','zz500'];exp={'sz50':50,'hs300':300,'zz500':500};snap={};rows=[];gone=[];prev={};last={}
for (nm,day),Q in M.groupby(['index','request']):
 assert (len(Q)==exp[nm] or (nm,day,len(Q))==('zz500','2021-09-30',499)) and Q.code.is_unique and Q.updateDate.nunique()==1 and Q.updateDate.iloc[0]<=day
 s=set(Q.code);snap[nm,day]=s;unk=s-set(C);rows.append(dict(index=nm,request=day,update=Q.updateDate.iloc[0],count=len(s),unknown=len(unk),changed=len(s^prev[nm])//2 if nm in prev else 0,age=(pd.Timestamp(day)-pd.Timestamp(Q.updateDate.iloc[0])).days));prev[nm]=s;last[nm]=day
 for c in unk:gone.append(dict(index=nm,request=day,code=c))
pd.DataFrame(gone,columns=['index','request','code']).to_csv(O/'unknown.csv',index=False);S=pd.DataFrame(rows);S.to_csv(O/'snapshot_audit.csv',index=False)
allq=[];over=[];membership=np.zeros((len(D),len(C),len(idx)),bool);requested=np.empty((len(D),len(idx)),dtype='<U10')
for k,nm in enumerate(idx):
 ds=sorted(d for a,d in snap if a==nm)
 for j,d in enumerate(D):
  pos=np.searchsorted(ds,d,side='left')-1
  if pos<0:continue
  q=ds[pos];assert q<d;requested[j,k]=q;names=snap[nm,q];membership[j,[ci[c] for c in names if c in ci],k]=True
for j,d in enumerate(D):
 if not membership[j].any():continue
 over.append(dict(date=d,hs300_zz500=int((membership[j,:,1]&membership[j,:,2]).sum()),sz50_hs300=int((membership[j,:,0]&membership[j,:,1]).sum()),sizes=' '.join(str(int(membership[j,:,k].sum())) for k in range(3)),request=requested[j,1]))
pd.DataFrame(over).to_csv(O/'daily_membership_audit.csv',index=False);close=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<1e-7);lr=np.where(good,np.log(close/ref),np.where(flat,0,np.nan)).astype(float);B=pd.read_csv(U/'daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].set_index('date')
for h in [5,20,60]:
 T=pd.DataFrame(lr).rolling(h,min_periods=h).sum().to_numpy()
 for k,nm in enumerate(idx):
  cur=np.array([c in snap[nm,last[nm]] for c in C])
  for j,d in enumerate(D):
   eligible=good[j]&(st[j]==0)&np.isfinite(T[j]);a=eligible&membership[j,:,k];b=eligible&cur
   if requested[j,2]=='2021-09-30' or a.sum()<exp[nm]*.7 or b.sum()<exp[nm]*.7:continue
   q=float((T[j,a]>0).mean());r=float((T[j,b]>0).mean());allq.append(dict(date=d,index=nm,h=h,request=requested[j,k],members=int(membership[j,:,k].sum()),known=int(a.sum()),current_known=int(b.sum()),breadth=q,current_hindsight=r,diff=q-r,market_breadth=B.loc[d,'b'+str(h)],member_return=float(np.expm1(T[j,a]).mean()),current_hindsight_return=float(np.expm1(T[j,b]).mean())))
Q=pd.DataFrame(allq);Q.to_csv(O/'breadth.csv',index=False);np.savez_compressed(O/'membership_safe.npz',dates=np.array(D,dtype='U10'),codes=np.array(C,dtype='U12'),indexes=np.array(idx,dtype='U5'),membership=membership,request=requested)
out=[]
for (nm,h),V in Q.groupby(['index','h']):
 for per,W in [('all',V),('early',V[V.date<'2024-01-01']),('recent',V[(V.date>='2024-01-01')&(V.date<='2026-08-06')]),('late',V[V.date>'2026-08-06'])]:
  row=dict(index=nm,h=h,period=per,dates=len(W),membership_coverage=W.known.mean()/exp[nm],diff_mean=W['diff'].mean(),mae=W['diff'].abs().mean(),p95=W['diff'].abs().quantile(.95),return_survivor_bias=(W.current_hindsight_return-W.member_return).mean())
  for th in [.2,.4,.6]:row['flip'+str(int(th*100))]=int(((W.breadth<=th)!=(W.current_hindsight<=th)).sum())
  out.append(row)
S0=pd.DataFrame(out);S0.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(snapshots=len(S),unknown_rows=len(gone),daily_dates=len(over),breadth_rows=len(Q),source_sha=meta['source_sha'],matrix_sha=hashlib.sha256((O/'membership_safe.npz').read_bytes()).hexdigest()),indent=2));print(S.groupby('index')[['changed','age','unknown']].agg(['mean','max']).round(2).to_string(),flush=True);print(S0.query("period=='all'").round(5).to_string(index=False),flush=True)


