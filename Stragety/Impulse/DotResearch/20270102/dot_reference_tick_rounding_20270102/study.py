from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_reference_tick_rounding_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';F=R/'dot_adjustment_reference_full_20270102';A=np.load(U/'raw_daily.npz');B=np.load(U/'monthly.npz');C=list(A['codes']);cm={c:i for i,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));md=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(md);valid=A['valid'];raw=A['close'];monthref=B['reference'];mm=B['price_match'];fixed=A['fixed'];sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
def tick(v):return np.floor(v*100+.5+1e-8)/100
Q=pd.read_csv(F/'reference_evidence_local.csv');Q['rounded']=tick(Q.new_reference);Q['round_exact']=(abs(Q.rounded-Q.actual_reference)<.0051);Q['source_exact']=(abs(Q.new_reference-Q.actual_reference)<.0051);Q['rounded_err']=abs((1+Q.actual_return)*Q.actual_reference/Q.rounded-1-Q.actual_return)
out=[]
for key,W in [('all',Q)]+list(Q.groupby('scope')):
 out.append(dict(scope=key,records=len(W),raw_exact=int(W.source_exact.sum()),rounded_exact=int(W.round_exact.sum()),raw_within10bp=int((W.new_err<=.001).sum()),rounded_within10bp=int((W.rounded_err<=.001).sum()),raw_over5pp=int((W.new_err>.05).sum()),rounded_over5pp=int((W.rounded_err>.05).sum())))
pd.DataFrame(out).to_csv(O/'dispute_rounding.csv',index=False)
# Independent actual 84 historical month-ends, recompute formula before monthly override.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[(GB.category==1)&(GB.datetime>=20200101)&(GB.datetime<=20261231)&GB.market.isin([0,1])].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB=GB[GB.instrument.isin(cm)];GB['day']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB=GB.dropna(subset=['day']);cols=['hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben'];GB=GB.drop_duplicates(['instrument','day']+cols);E={}
for (c,day),W in GB.groupby(['instrument','day']):
 v=[float(W.iloc[0][k]) for k in cols];E.setdefault(c,[]).append((day,None if len(W)!=1 or not np.isfinite(v).all() or min(v)<0 else (v[0]/10,v[1],v[2]/10,v[3]/10)))
Z=[]
for k,c in enumerate(C):
 ii=np.flatnonzero(valid[:,k])
 if len(ii)<2:continue
 close=raw[ii,k].astype(float);ref=np.r_[close[0],close[:-1]];acts=np.zeros(len(ii),int);bad=np.zeros(len(ii),bool)
 for day,event in sorted(E.get(c,[])):
  j=np.searchsorted(ii,d.searchsorted(day))
  if j==0 or j>=len(ii):continue
  if event is None:bad[j]=True;continue
  ca,rp,bo,ri=event;ref[j]=(ref[j]-ca+rp*ri)/(1+bo+ri);acts[j]+=1
 for m,i in enumerate(mi):
  actual=monthref[m,k]
  # Note monthly arrays loaded once below; this line replaced to avoid repeated npz reloading.
  if not mm[m,k] or not np.isfinite(actual) or actual<=0:continue
  j=np.searchsorted(ii,i)
  if j==0 or j>=len(ii) or ii[j]!=i or not acts[j] or bad[j] or ref[j]<=0:continue
  q=float(actual);r=float(ref[j]);rr=tick(r);cl=float(close[j]);Z.append(dict(fixed=bool(fixed[k]),date=str(md[m].date()),raw_error=abs(cl/r-cl/q),round_error=abs(cl/rr-cl/q),raw_exact=abs(r-q)<.0051,round_exact=abs(rr-q)<.0051,exact_tick=abs(rr-q)<.00001))
Z=pd.DataFrame(Z);S=[]
for key,W in [('all',Z)]+list(Z.groupby('fixed')):
 S.append(dict(scope=key,pairs=len(W),raw_within10bp=int((W.raw_error<=.001).sum()),round_within10bp=int((W.round_error<=.001).sum()),raw_ref_within_half_tick=int(W.raw_exact.sum()),round_ref_within_half_tick=int(W.round_exact.sum()),round_exact_price=int(W.exact_tick.sum()),raw_median=float(W.raw_error.median()),round_median=float(W.round_error.median())))
pd.DataFrame(S).to_csv(O/'monthly_actual_rounding.csv',index=False);(O/'result.json').write_text(json.dumps(dict(disputes=len(Q),monthly_action_pairs=len(Z),method='nearest one-cent tick, half-up, empirical actual prior-reference validation; no assumption special restructure formula known'),indent=2));print(pd.DataFrame(out).to_string(index=False));print(pd.DataFrame(S).to_string(index=False),flush=True)

