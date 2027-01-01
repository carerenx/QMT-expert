from pathlib import Path
import numpy as np,pandas as pd,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_daily_20270102';W=R/'dot_wide_daily_20270102';G=R/'dot_tdx_gbbq_20270102';P=R/'dot_late_daily_probe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(O/'official_fixed_2020_2026.npz');C=list(A['codes']);D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));CI={c:i for i,c in enumerate(C)}
rawopen=A['open'];rawclose=A['close'];amount=A['amount'];volraw=A['vol_raw'];valid=A['valid'];units=A['units'];del A
Q=pq.read_table(W/'historical_daily_2026.parquet',columns=['instrument','date','close','hfq_open','hfq_close','factor','raw_valid','adjustment_valid','tradestatus','is_st','list_state']).to_pandas().sort_values(['date','instrument']);Q.date=pd.to_datetime(Q.date);qd=pd.DatetimeIndex(Q.date.unique());qi=D.get_indexer(qd);assert (qi>=0).all() and Q.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C
sh=(len(qd),len(C));qc=Q.hfq_close.to_numpy().reshape(sh);qgood=(Q.raw_valid&Q.adjustment_valid&(Q.tradestatus=='1')).to_numpy().reshape(sh)&np.isfinite(qc);qst=Q.is_st.to_numpy().reshape(sh);qls=Q.list_state.to_numpy().reshape(sh)
S=pq.read_table(P/'shared_close.parquet').to_pandas();S=S[S['product']=='STOCK'];S.date=pd.to_datetime(S.date);S=S[S.instrument.isin(CI)];last=qd[-1];new=D[D>last];newix=D.get_indexer(new);assert len(new)==29
GB=pq.read_table(G/'gbbq_latest.parquet').to_pandas();GB=GB[(GB.category==1)&(GB.datetime>=20190101)&(GB.datetime<=20261231)&GB.market.isin([0,1])].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB=GB[GB.instrument.isin(CI)]
GB['day']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB=GB.dropna(subset=['day']);cols=['hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben'];GB=GB.drop_duplicates(['instrument','day']+cols)
events={};conflict=set()
for (c,day),Z in GB.groupby(['instrument','day']):
 if len(Z)!=1:conflict.add((c,day));continue
 a=Z.iloc[0];vals=[float(a[k]) for k in cols]
 if not np.isfinite(vals).all() or min(vals)<0:conflict.add((c,day));continue
 cash,rightprice,bonus,rights=vals;events.setdefault(c,[]).append((day,cash/10,rightprice,bonus/10,rights/10))
for c in events:events[c].sort()
def ref_between(c,p,prev,day):
 # Ex-date can occur during suspension; apply all already-effective actions in order before next observed trade.
 ec=0
 for a in events.get(c,[]):
  x,ca,rp,bo,ri=a
  if prev<x<=day:
   p=(p-ca+rp*ri)/(1+bo+ri);ec+=1
   if p<=0 or not np.isfinite(p):return np.nan,ec
 if any(prev<x<=day for cc,x in conflict if cc==c):return np.nan,ec
 return p,ec
n=len(new);op=np.full((n,len(C)),np.nan);cl=op.copy();ref=op.copy();status=np.full((n,len(C)),'unknown',dtype='U12');listed=np.zeros((n,len(C)),bool);age=np.full((n,len(C)),999,int)
stock_audit=[];oldpairs=old1=old10=oldevents=event1=event10=0;newcorp=0;anchors=0;invalid=[]
SX=S.set_index(['date','instrument'])
for k,c in enumerate(C):
 # Historical factor audit: consecutive observed official trading dates with both qtrade adjusted-valid observations.
 pos=np.flatnonzero(valid[qi,k]);n0=n1=n10=ne=ne1=ne10=0
 for l,r in zip(pos[:-1],pos[1:]):
  if not(qgood[l,k] and qgood[r,k]):continue
  pp,ec=ref_between(c,float(rawclose[qi[l],k]),qd[l],qd[r]);expected=qc[r,k]/qc[l,k]-1
  if not np.isfinite(pp):continue
  obs=float(rawclose[qi[r],k])/pp-1;err=abs(obs-expected);n0+=1;n1+=err<=.0001;n10+=err<=.001
  if ec:ne+=1;ne1+=err<=.0001;ne10+=err<=.001
 oldpairs+=n0;old1+=n1;old10+=n10;oldevents+=ne;event1+=ne1;event10+=ne10
 j0=np.flatnonzero(qgood[:,k]&valid[qi,k]);prevst='unknown';prevlist=False;lastst=-999
 # Last status from last day of formal source, never backfill from new date.
 if qst[-1,k] in ('0','1') and qls[-1,k]=='LISTED':prevst=str(qst[-1,k]);prevlist=True;lastst=-1
 if not len(j0):invalid.append(c);continue
 a=j0[-1];prev=qd[a];pc=float(rawclose[qi[a],k]);ac=float(qc[a,k]);anchors+=1;broken=False
 for j,day in enumerate(new):
  if (day,c) in SX.index:
   z=SX.loc[(day,c)]
   if z.is_st in ('0','1') and z.list_state=='LISTED':prevst=str(z.is_st);prevlist=True;lastst=j
   elif z.list_state=='DELISTED':prevst='unknown';prevlist=False;lastst=j
  status[j,k]=prevst;listed[j,k]=prevlist;age[j,k]=j-lastst
  if not valid[newix[j],k] or broken:continue
  rr,ec=ref_between(c,pc,prev,day);newcorp+=ec
  if not np.isfinite(rr):broken=True;continue
  ref[j,k]=rr;scale=ac/rr;op[j,k]=float(rawopen[newix[j],k])*scale;cl[j,k]=float(rawclose[newix[j],k])*scale;prev=day;pc=float(rawclose[newix[j],k]);ac=cl[j,k]
 stock_audit.append(dict(code=c,pairs=n0,within1bp=n1,within10bp=n10,corporate_pairs=ne,corp_within1bp=ne1,corp_within10bp=ne10,new_valid=int(np.isfinite(cl[:,k]).sum())))
 if (k+1)%500==0:print('adjustment audited',k+1,len(C),flush=True)
np.savez_compressed(O/'extended_2026.npz',dates=np.array(new.strftime('%Y-%m-%d'),dtype='U10'),codes=np.array(C),raw_open=rawopen[newix],raw_close=rawclose[newix],amount=amount[newix],volume_raw=volraw[newix],volume_units=units[newix],raw_valid=valid[newix],adj_open=op,adj_close=cl,ref=ref,status=status,listed=listed,status_age=age)
pd.DataFrame(stock_audit).to_csv(O/'adjustment_audit_local.csv',index=False)
# Compare observed 13-day shared prices, by consecutive actual valid dates, so absolute factor normalization can differ.
pairs=ok1=ok10=0;abs_pairs=abs_match=0;disagreement=set()
for c,Z in S[(S.date>last)&S.adjusted_valid].groupby('instrument'):
 k=CI[c];Z=Z.sort_values('date');ix=new.get_indexer(Z.date);assert (ix>=0).all();f=cl[ix,k];y=Z.hfq_close.to_numpy();good=np.isfinite(f)&np.isfinite(y)&(y>0)
 abs_pairs+=int(good.sum());abs_match+=int((good&(abs(f/y-1)<=.0001)).sum())
 for j in range(1,len(ix)):
  if not(good[j-1] and good[j]):continue
  err=abs(f[j]/f[j-1]-y[j]/y[j-1]);pairs+=1;ok1+=err<=.0001;ok10+=err<=.001
  if err>.001:disagreement.add(c)
(O/'adjustment_disagreement_local.json').write_text(json.dumps(sorted(disagreement)))
coverage=pd.DataFrame(dict(date=new.astype(str),official_raw_valid=valid[newix].sum(1),adjusted_valid=np.isfinite(cl).sum(1),known_same_day=(age==0).sum(1),last_known_nonst=((status=='0')&listed).sum(1),stale_status_gt10=(age>10).sum(1)))
coverage.to_csv(O/'extension_coverage.csv',index=False);print(coverage.to_string(index=False))
res=dict(formal_2026_adj_return_pairs=oldpairs,formal_within1bp=int(old1),formal_within10bp=int(old10),formal_corporate_pairs=oldevents,formal_corporate_within1bp=int(event1),formal_corporate_within10bp=int(event10),shared_new_return_pairs=pairs,shared_new_within1bp=int(ok1),shared_new_within10bp=int(ok10),shared_new_absolute_pairs=abs_pairs,shared_new_abs_normalized_match=abs_match,new_corporate_applied=newcorp,anchors=anchors,ambiguous_event_count=len(conflict),new_adjusted_valid=int(np.isfinite(cl).sum()),new_days=n,last=str(new[-1].date()),rights_sha256=json.loads((G/'source.json').read_text())['parquet_sha256'])
(O/'extension_audit.json').write_text(json.dumps(res,indent=2));print(res)
