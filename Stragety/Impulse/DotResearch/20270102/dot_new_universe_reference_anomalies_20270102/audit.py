from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_new_universe_reference_anomalies_20270102';U=R/'dot_all_monthly_universe_20270102';prev=R/'dot_adjustment_reference_full_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(prev/'adjusted_verified_patch.npz');C=list(A['codes']);assert list(Z['codes'])==C;cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));raw={x:A[x] for x in ['open','high','low','close','valid']};ADJ=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];man=json.loads((O/'source_manifest.json').read_text());T=pd.read_csv(O/'selection.csv');sus=pd.read_csv(O/'suspects_local.csv');rows=[];patch=[]
assert len(man)==len(T)==238
for z in man:
 p=O/'raw'/(z['code'].replace('.','_')+'_'+z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});a=T[(T.code==z['code'])&(T.date==z['date'])].iloc[0];i=d.get_loc(pd.Timestamp(z['date']));k=cm[z['code']];assert not A['fixed'][k]
 out=dict(code=z['code'],date=z['date'],scope=z['scope'],available=len(Q),valid=bool(raw['valid'][i,k]),actual_traded=bool(len(Q) and Q.tradestatus.iloc[0]=='1'),raw_match=False,actual_reference=np.nan,inferred_reference=float(ref[i,k]),inferred_return=float(raw['close'][i,k]/ref[i,k]-1),actual_return=np.nan,err=np.nan,actual_outside_normal=False)
 if len(Q) and out['actual_traded'] and out['valid']:
  q=Q.iloc[0];assert q.code==z['code'] and q.date==z['date'];match=max(abs(float(q[k0])-float(raw[k0][i,k])) for k0 in ['open','high','low','close'])<.005;out['raw_match']=match;actual=float(q.preclose)
  if match and np.isfinite(actual) and actual>0:
   ret=float(q.close)/actual-1;out.update(actual_reference=actual,actual_return=ret,err=abs(out['inferred_return']-ret))
   if z['scope']=='outside_normal_limit':
    s=sus[(sus.code==z['code'])&(sus.date==z['date'])].iloc[0];out['actual_outside_normal']=abs(ret)>s.limit+.011/actual+.0001
   if abs(ref[i,k]-actual)>.0005:patch.append(dict(code=z['code'],date=z['date'],day_index=i,code_index=k,old_ref=float(ref[i,k]),new_ref=actual,scope=z['scope'],source_sha=z['sha256']))
 rows.append(out)
F=pd.DataFrame(rows);F.to_csv(O/'reference_evidence_local.csv',index=False);P=pd.DataFrame(patch);P.to_csv(O/'patch_local.csv',index=False);s=[]
for name,W in [('all',F)]+list(F.groupby('scope')):
 V=W[W.raw_match&W.actual_return.notna()];s.append(dict(scope=name,requested=len(W),available=int(W.available.sum()),actual_traded=int(W.actual_traded.sum()),raw_exact=int(W.raw_match.sum()),usable=len(V),within10bp=int((V.err<=.001).sum()),over5pp=int((V.err>.05).sum()),median_err=V.err.median(),actual_outside_normal=int(V.actual_outside_normal.sum()),patches=int((P.scope==name).sum()) if name!='all' else len(P)))
S=pd.DataFrame(s);S.to_csv(O/'source_audit_summary.csv',index=False);print(S.to_string(index=False,float_format=lambda x:f'{x:.6f}'))
for k,W in P.groupby('code_index'):
 change={int(x.day_index):float(x.new_ref) for x in W.itertuples()};ii=np.flatnonzero(raw['valid'][:,k]);fac=1.;last=None
 for i in ii:
  if seg[i,k]!=last:fac=1.;last=seg[i,k]
  if i in change:fac*=float(ref[i,k])/change[i];ref[i,k]=change[i]
  ADJ[i,k]*=fac;AO[i,k]*=fac
for x in P.itertuples():
 i=x.day_index;k=x.code_index;assert abs(float(ref[i,k])-x.new_ref)<.00001
 prev0=np.flatnonzero(raw['valid'][:i,k])
 if len(prev0) and seg[prev0[-1],k]==seg[i,k]:assert abs(ADJ[i,k]/ADJ[prev0[-1],k]-raw['close'][i,k]/x.new_ref)<2e-6
np.savez_compressed(O/'adjusted_verified_combined.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),adj_close=ADJ,adj_open=AO,ref=ref,segment=seg)
res=dict(records=len(F),patches=len(P),source_hash=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest(),combined_sha=hashlib.sha256((O/'adjusted_verified_combined.npz').read_bytes()).hexdigest(),prior_full_sha=hashlib.sha256((prev/'adjusted_verified_patch.npz').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

