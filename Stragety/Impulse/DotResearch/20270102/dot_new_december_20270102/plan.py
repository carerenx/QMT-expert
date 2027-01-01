from pathlib import Path
import sys,json,hashlib,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');P=R/'dot_late_daily_probe_20270102';OUT=R/'dot_new_december_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
W=R/'dot_wide_daily_20270102';p=P/'shared_close.parquet';meta=json.loads((P/'data_shared_close_tree.json').read_text())[0];assert hashlib.sha256(p.read_bytes()).hexdigest()==meta['lfs']['oid']
B=pq.read_table(p).to_pandas();B.date=pd.to_datetime(B.date);B=B[B['product']=='STOCK'];assert not B.duplicated(['date','instrument']).any()
A=pq.read_table(W/'historical_daily_2026.parquet',columns=['instrument','date','close','hfq_close','factor','amount','raw_valid','adjustment_valid','is_st','tradestatus','list_state']).to_pandas();A.date=pd.to_datetime(A.date)
X=A.merge(B,on=['instrument','date']);V=X[X.raw_valid_x&X.raw_valid_y];assert (V.close==V.raw_close).all();Y=V[V.adjustment_valid&V.adjusted_valid]
bad=set(Y[~np.isclose(Y.factor_x,Y.factor_y,rtol=1e-7,atol=1e-7)].instrument)
# Membership set from first shared date only, not future coverage; adjustment mismatch detected only in overlap.
C=sorted(set(B[B.date==B.date.min()].instrument)&set(A.instrument)-bad);Cmap={c:i for i,c in enumerate(C)}
dates=pd.DatetimeIndex(sorted(A.date.unique()))[-80:];new=pd.DatetimeIndex(sorted(B[B.date>dates[-1]].date.unique()));d=dates.append(new)
assert len(new)==13 and str(new[-1].date())=='2026-12-09'
def getframe(Q,index,col):return Q.pivot(index='date',columns='instrument',values=col).reindex(index=index,columns=C).to_numpy()
A=A[A.instrument.isin(C)&A.date.isin(dates)];B=B[B.instrument.isin(C)]
validA=A.raw_valid&A.adjustment_valid&(A.is_st=='0')&(A.tradestatus=='1')&(A.list_state=='LISTED');validB=B.raw_valid&B.adjusted_valid&(B.is_st=='0')&(B.tradestatus=='1')&(B.list_state=='LISTED')
A['v']=validA;B['v']=validB
hclose=np.concatenate([np.where(getframe(A,dates,'v'),getframe(A,dates,'hfq_close'),np.nan),np.where(getframe(B,new,'v'),getframe(B,new,'hfq_close'),np.nan)])
rawclose=np.concatenate([getframe(A,dates,'close'),getframe(B,new,'raw_close')]);amt=np.concatenate([np.where(getframe(A,dates,'v'),getframe(A,dates,'amount'),np.nan),np.where(getframe(B,new,'v'),getframe(B,new,'amount'),np.nan)])
D=pd.DataFrame(hclose);daily=np.log(D).diff().to_numpy();r20=(D/D.shift(20)-1).to_numpy();r5=(D/D.shift(5)-1).to_numpy();vol=pd.DataFrame(daily).rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(amt).rolling(20,min_periods=20).median().shift(1).to_numpy()
eligible=np.isfinite(hclose)&(liq>=1e8)&(rawclose>=3)&(rawclose<=90)&np.isfinite(vol)&(vol>0)&np.isfinite(r5)
G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);ip=R/'industry72'/'industries.csv';I=pd.read_csv(ip,encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;IND=np.array([I.get(c[3:],'') for c in C])
R0=R/'dot_etf_new_time_20270102';src=(R0/'study.py').read_text(encoding='utf8').split("common=pd.DatetimeIndex")[0];ns={};exec(compile(src,'verified_etf_daily','exec'),ns);etf=ns['F']['510300'].reindex(d);assert etf.adj.notna().all();er20=etf.adj.pct_change(20)
rows=[];anchor=len(dates)-1
for g in range(5):
 tgt=np.flatnonzero((G==g)&(IND!=''));res=np.full((len(d),len(tgt)),np.nan);sal=res.copy()
 for k in sorted(set(IND)-{''}):
  p=np.flatnonzero((G!=g)&(IND==k));q=np.flatnonzero(IND[tgt]==k)
  if len(p)<10 or not len(q):continue
  H=np.where(eligible[:,p],daily[:,p],np.nan);n=np.isfinite(H).sum(axis=1);med=np.nanmedian(H,axis=1);mad=np.nanmedian(np.abs(H-med[:,None]),axis=1)
  rr=daily[:,tgt[q]]-med[:,None];rr[n<10,:]=np.nan;res[:,q]=rr;sal[:,q]=np.abs(rr)/np.maximum(mad[:,None],.005)
 sm=pd.DataFrame(sal).rolling(20,min_periods=15).mean().to_numpy();res20=pd.DataFrame(res).rolling(20,min_periods=15).sum().to_numpy()
 for h,clocks in [(5,[0,2]),(12,[0])]:
  for clock in clocks:
   for j in range(anchor+clock,len(d)-h-1,h+1):
    pp=eligible[j]&(G!=g)&np.isfinite(r20[j]);q=eligible[j,tgt]&np.isfinite(sm[j])&np.isfinite(res20[j]);i=np.flatnonzero(q)
    if len(i)<40 or pp.sum()<300:continue
    breadth=float((r20[j,pp]>0).mean());e=er20.iloc[j];state='bull' if e>0 and breadth>=.60 else 'bear' if e<0 and breadth<=.40 else 'mixed'
    order=i[np.argsort(sm[j,i],kind='stable')];lo=order[:len(order)//3];hi=order[-len(order)//3:]
    choose=lambda ix,sign:tgt[np.array(sorted(ix,key=lambda k:(sign*res20[j,k],C[tgt[k]]))[:5])]
    arm=dict(low_winner=choose(lo,-1),high_winner=choose(hi,-1),high_loser=choose(hi,1),lowvol=np.array(sorted(tgt[i],key=lambda k:(vol[j,k],C[k]))[:5]))
    for a,sel in arm.items():
     for k in sel:
      c=C[k];label=float(hclose[j+h+1,k]/hclose[j+1,k]-1-.006) if np.isfinite(hclose[j+h+1,k]) and np.isfinite(hclose[j+1,k]) else None
      rows.append(dict(h=h,clock=clock,group=g,signal=str(d[j].date()),entry=str(d[j+1].date()),exit=str(d[j+h+1].date()),state=state,peer_n=int(pp.sum()),target_n=len(i),arm=a,instrument=c,close_proxy=label,etf_close=float(etf.adj.iloc[j+h+1]/etf.adj.iloc[j+1]-1-.002),etf_open=float(etf.adj_open.iloc[j+h+1]/etf.adj_open.iloc[j+1]-1-.002)))
Q=pd.DataFrame(rows);Q.to_csv(OUT/'plans.csv',index=False);need=sorted(Q.instrument.unique())
assert len(need)<=300,('bounded data requests exceeded',len(need))
(OUT/'plan_result.json').write_text(json.dumps(dict(revision='382b312d486153a9ae89aefcbd25e1d3c0204f8e',snapshot_rows=len(B),first_members=2759,overlap_rows=len(X),raw_exact=len(V),adjusted_exact=int(np.isclose(Y.factor_x,Y.factor_y,rtol=1e-7,atol=1e-7).sum()),excluded_factor_codes=len(bad),stock_universe=len(C),new_dates=len(new),last=str(new[-1].date()),planned=len(Q),unique_requests=len(need),industry_sha256=hashlib.sha256(ip.read_bytes()).hexdigest(),shared_sha256=meta['lfs']['oid']),indent=2))
print('new',new.tolist(),'plans',len(Q),'requests',len(need));print(Q.groupby(['h','clock','signal','state']).size().to_string())
