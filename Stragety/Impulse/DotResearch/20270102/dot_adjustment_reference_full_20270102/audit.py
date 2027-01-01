from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adjustment_reference_full_20270102';U=R/'dot_all_monthly_universe_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));raw={x:A[x] for x in ['open','high','low','close','valid']};ADJ=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];man=json.loads((O/'source_manifest.json').read_text());T=pd.read_csv(O/'selection.csv');rows=[];patch=[]
for z in man:
 p=O/'raw'/(z['code'].replace('.','_')+'_'+z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});a=T[(T.instrument==z['code'])&(T.date==z['date'])].iloc[0];i=d.get_loc(pd.Timestamp(z['date']));k=cm[z['code']]
 out=dict(code=z['code'],date=z['date'],scope=z['scope'],existing_new=a.new_return,existing_old=a.old_return,existing_diff=a['diff'],available=len(Q),valid=bool(raw['valid'][i,k]),actual_traded=bool(len(Q) and Q.tradestatus.iloc[0]=='1'),raw_match=False,actual_reference=np.nan,new_reference=float(ref[i,k]),new_daily_return=float(raw['close'][i,k]/ref[i,k]-1),actual_return=np.nan,new_err=np.nan,old_err=np.nan,direct=False)
 if len(Q) and out['actual_traded'] and out['valid']:
  q=Q.iloc[0];assert q.code==z['code'] and q.date==z['date'];match=max(abs(float(q[k0])-float(raw[k0][i,k])) for k0 in ['open','high','low','close'])<.005;out['raw_match']=match;actual=float(q.preclose)
  if match and np.isfinite(actual) and actual>0:
   ret=float(q.close)/actual-1;out.update(actual_reference=actual,actual_return=ret,new_err=abs(out['new_daily_return']-ret),old_err=abs(a.old_return-ret),direct=abs(a.new_return-out['new_daily_return'])<.00001)
   if abs(ref[i,k]-actual)>.0005:patch.append(dict(code=z['code'],date=z['date'],day_index=i,code_index=k,old_ref=float(ref[i,k]),new_ref=actual,scope=z['scope'],source_sha=z['sha256']))
 rows.append(out)
F=pd.DataFrame(rows);F.to_csv(O/'reference_evidence_local.csv',index=False);P=pd.DataFrame(patch);P.to_csv(O/'patch_local.csv',index=False);s=[]
for name,W in [('all',F)]+list(F.groupby('scope')):
 V=W[W.raw_match&W.actual_return.notna()];D=V[V.direct];s.append(dict(scope=name,requested=len(W),available=int(W.available.sum()),actual_traded=int(W.actual_traded.sum()),raw_exact=int(W.raw_match.sum()),usable=len(V),direct=len(D),new_within10bp=int((D.new_err<=.001).sum()),old_within10bp=int((D.old_err<=.001).sum()),new_better=int((D.new_err<D.old_err).sum()),old_better=int((D.old_err<D.new_err).sum()),both_over10bp=int(((D.new_err>.001)&(D.old_err>.001)).sum()),new_over5pp=int((D.new_err>.05).sum()),old_over5pp=int((D.old_err>.05).sum()),median_new_err=D.new_err.median(),median_old_err=D.old_err.median(),patches=int((P.scope==name).sum()) if name!='all' else len(P)))
S=pd.DataFrame(s);S.to_csv(O/'summary.csv',index=False);print(S.to_string(index=False,float_format=lambda x:f'{x:.6f}'))
# Build isolated exact source-reference patch, never overwrite source. Preserve unresolved segment reset.
for k,W in P.groupby('code_index'):
 change={int(x.day_index):float(x.new_ref) for x in W.itertuples()};ii=np.flatnonzero(raw['valid'][:,k]);fac=1.;last=None
 for i in ii:
  if seg[i,k]!=last:fac=1.;last=seg[i,k]
  if i in change:fac*=float(ref[i,k])/change[i];ref[i,k]=change[i]
  ADJ[i,k]*=fac;AO[i,k]*=fac
# Independent verify corrected actual reference and direct within-segment returns when previous observed session exists.
for x in P.itertuples():
 i=x.day_index;k=x.code_index;assert abs(float(ref[i,k])-x.new_ref)<.00001
 prev=np.flatnonzero(raw['valid'][:i,k])
 if len(prev) and seg[prev[-1],k]==seg[i,k]:assert abs(ADJ[i,k]/ADJ[prev[-1],k]-raw['close'][i,k]/x.new_ref)<2e-6
np.savez_compressed(O/'adjusted_verified_patch.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),adj_close=ADJ,adj_open=AO,ref=ref,segment=seg)
res=dict(records=len(F),patches=len(P),source_hash=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest(),patch_sha=hashlib.sha256((O/'adjusted_verified_patch.npz').read_bytes()).hexdigest(),source_sha=hashlib.sha256((U/'adjusted_daily.npz').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)


