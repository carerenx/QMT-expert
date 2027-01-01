from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_all_monthly_universe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(O/'raw_daily.npz');B=np.load(O/'monthly.npz');C=list(A['codes']);assert list(B['codes'])==C;cm={c:i for i,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));md=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(md);assert (mi>=0).all();sh=(len(d),len(C));fixed=A['fixed'];valid=A['valid'];rawopen=A['open'];rawclose=A['close'];monthref=B['reference'];mm=B['price_match']
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[(GB.category==1)&(GB.datetime>=20200101)&(GB.datetime<=20261231)&GB.market.isin([0,1])].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB=GB[GB.instrument.isin(cm)]
GB['day']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB=GB.dropna(subset=['day']);cols=['hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben'];GB=GB.drop_duplicates(['instrument','day']+cols);E={}
for (c,day),Q in GB.groupby(['instrument','day']):
 a=Q.iloc[0];v=[float(a[k]) for k in cols]
 if len(Q)!=1 or not np.isfinite(v).all() or min(v)<0:E.setdefault(c,[]).append((day,None))
 else:E.setdefault(c,[]).append((day,(v[0]/10,v[1],v[2]/10,v[3]/10)))
for c in E:E[c].sort()
ADJ=np.full(sh,np.nan,np.float64);AO=np.full(sh,np.nan,np.float64);REF=np.full(sh,np.nan,np.float32);seg=np.full(sh,-1,np.int16);records=[]
for k,c in enumerate(C):
 ii=np.flatnonzero(valid[:,k])
 if not len(ii):continue
 close=rawclose[ii,k].astype(float);ref=np.r_[close[0],close[:-1]];conf=np.zeros(len(ii),bool);actions=np.zeros(len(ii),int)
 for day,event in E.get(c,[]):
  j=np.searchsorted(ii,d.searchsorted(day)); # first real traded date at/after ex date
  if j==0 or j>=len(ii):continue
  if event is None:conf[j]=True;continue
  ca,rp,bo,ri=event;ref[j]=(ref[j]-ca+rp*ri)/(1+bo+ri);actions[j]+=1
 bad=~np.isfinite(ref)|(ref<=0)|conf;ref0=ref.copy();matched=0;pair=0;err10=0;evp=0;evm=0
 for m,i in enumerate(mi):
  if not mm[m,k] or not np.isfinite(monthref[m,k]) or monthref[m,k]<=0:continue
  j=np.searchsorted(ii,i)
  if j>=len(ii) or ii[j]!=i or j==0:continue
  pair+=1;err=abs(ref0[j]-monthref[m,k]);matched+=err<.0051;err10+=err/max(monthref[m,k],1e-6)<=.001
  if actions[j]:evp+=1;evm+=err<.0051
  # Actual monthly observed reference supersedes inferred ex-date reference only for that session.
  ref[j]=monthref[m,k];bad[j]=False
 # Break adjustment chain at unresolved event. Within-segment labels only.
 ref[bad]=close[bad];ratio=close/ref;groups=np.cumsum(bad).astype(np.int16);adj=np.empty(len(ii),float)
 for z in np.unique(groups):
  sl=groups==z;q=np.cumprod(ratio[sl]);adj[sl]=q*close[np.flatnonzero(sl)[0]]
 aopen=adj/close*rawopen[ii,k];assert np.all(np.isfinite(adj)) and np.all(adj>0) and np.all(np.isfinite(aopen));ADJ[ii,k]=adj;AO[ii,k]=aopen;REF[ii,k]=ref;seg[ii,k]=groups
 records.append(dict(code=c,fixed=bool(fixed[k]),traded_days=len(ii),raw_month_pairs=pair,ref_exact=matched,ref_within10bp=err10,action_month_pairs=evp,action_month_exact=evm,unresolved_breaks=int(bad.sum()),known_actions=int(actions.sum())))
 if (k+1)%500==0:print('daily adjusted',k+1,len(C),flush=True)
U=pd.DataFrame(records);U.to_csv(O/'adjustment_coverage_local.csv',index=False)
# Cross-source historical adjusted returns on common fixed stocks, by consecutive actual trades and matching segment.
W=R/'dot_wide_daily_20270102';m=json.loads((W/'source.json').read_text());rows=[]
for e in sorted(m['files'],key=lambda x:x['path']):
 p=W/Path(e['path']).name;Q=pq.read_table(p,columns=['instrument','date','hfq_close','raw_valid','adjustment_valid','tradestatus']).to_pandas();Q.date=pd.to_datetime(Q.date);Q=Q[Q.instrument.isin(cm)].sort_values(['instrument','date']);Q=Q[Q.raw_valid&Q.adjustment_valid&Q.tradestatus.eq('1')&Q.hfq_close.notna()];ix=d.get_indexer(Q.date);k=Q.instrument.map(cm).to_numpy();Q['new']=ADJ[ix,k];Q['seg']=seg[ix,k];Q['new_return']=Q.groupby('instrument').new.pct_change(fill_method=None);Q['old_return']=Q.groupby('instrument').hfq_close.pct_change(fill_method=None);Q['prev_seg']=Q.groupby('instrument').seg.shift();g=np.isfinite(Q.new_return)&np.isfinite(Q.old_return)&(Q.seg==Q.prev_seg)&(Q.seg>=0);err=abs(Q.new_return[g]-Q.old_return[g]);rows.append(dict(year=int(Q.date.min().year),pairs=len(err),within1bp=int((err<=.0001).sum()),within10bp=int((err<=.001).sum()),median=float(err.median()),max=float(err.max())))
A0=pd.DataFrame(rows);A0.to_csv(O/'adjusted_cross_source.csv',index=False)
np.savez_compressed(O/'adjusted_daily.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),adj_close=ADJ,adj_open=AO,ref=REF,segment=seg)
res=dict(codes=len(C),reference_pairs=int(U.raw_month_pairs.sum()),reference_match=int(U.ref_exact.sum()),added_pairs=int(U[~U.fixed].raw_month_pairs.sum()),added_match=int(U[~U.fixed].ref_exact.sum()),known_actions=int(U.known_actions.sum()),unresolved_breaks=int(U.unresolved_breaks.sum()),historical_adjusted_pairs=int(A0.pairs.sum()),within1bp=int(A0.within1bp.sum()),within10bp=int(A0.within10bp.sum()),adjusted_sha=hashlib.sha256((O/'adjusted_daily.npz').read_bytes()).hexdigest());(O/'adjusted_result.json').write_text(json.dumps(res,indent=2));print(res,flush=True);print(A0.to_string(index=False))

