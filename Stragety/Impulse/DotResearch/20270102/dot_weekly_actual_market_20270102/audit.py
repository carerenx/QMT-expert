from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,re
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_weekly_actual_market_20270102';U=R/'dot_all_monthly_universe_20270102';prev=R/'dot_new_universe_reference_anomalies_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(prev/'adjusted_verified_combined.npz');C=list(A['codes']);assert list(Z['codes'])==C;cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));raw={x:A[x] for x in ['open','high','low','close','valid']};fixed=A['fixed'];ADJ=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];man=json.loads((O/'source_manifest.json').read_text());dates=pd.DatetimeIndex(pd.to_datetime(man['dates']));sh=(len(dates),len(C));present=np.zeros(sh,bool);trade=np.zeros(sh,bool);st=np.full(sh,-1,np.int8);match=np.zeros(sh,bool);Y={k:np.full(sh,np.nan,np.float64) for k in ['reference','turn','pb','pe','ps','pcf','volume','amount']};rows=[];patch=[];outside=[];pat=r'^(sh\.(600|601|603|605|688|689)|sz\.(000|001|002|003|300|301))\d{3}$'
first=np.argmax(raw['valid'],axis=0)
assert len(man['files'])==len(dates)==359
for j,e in enumerate(man['files']):
 p=O/'raw'/(e['date']+'.csv');assert p.stat().st_size==e['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'];q=pd.read_csv(p,dtype={'code':str,'isST':str,'tradestatus':str});q=q[q.code.str.match(pat)].copy();assert q.date.nunique()==1 and q.date.iloc[0]==e['date'] and not q.code.duplicated().any();i=d.get_loc(dates[j])
 u=q[~q.code.isin(cm)];outside.extend(dict(date=e['date'],code=z.code,traded=(z.tradestatus=='1')) for z in u.itertuples())
 q=q[q.code.isin(cm)].copy();k=np.array([cm[c] for c in q.code]);present[j,k]=True;t=q.tradestatus.eq('1').to_numpy();trade[j,k]=t;st[j,k]=pd.to_numeric(q.isST,errors='coerce').fillna(-1).astype(np.int8).to_numpy();a=q[['open','high','low','close']].to_numpy(float);original=np.stack([raw[f][i,k] for f in ['open','high','low','close']],axis=1);m=t&raw['valid'][i,k]&(abs(a-original).max(axis=1)<.005);match[j,k]=m
 for k0,f in [('reference','preclose'),('turn','turn'),('pb','pbMRQ'),('pe','peTTM'),('ps','psTTM'),('pcf','pcfNcfTTM'),('volume','volume'),('amount','amount')]:
  if f in q:Y[k0][j,k]=pd.to_numeric(q[f],errors='coerce').to_numpy()/(100 if k0=='turn' else 1)
 rr=Y['reference'][j,k];known=m&np.isfinite(rr)&(rr>0)&np.isfinite(ref[i,k])&(ref[i,k]>0)&(i>first[k]);err=np.full(len(k),np.nan);err[known]=abs(raw['close'][i,k[known]]/rr[known]-raw['close'][i,k[known]]/ref[i,k[known]])
 need=known&(abs(rr-ref[i,k])>.0005)
 for a0 in np.flatnonzero(need):patch.append(dict(date=e['date'],code=q.code.iloc[a0],day_index=i,code_index=int(k[a0]),fixed=bool(fixed[k[a0]]),old_ref=float(ref[i,k[a0]]),new_ref=float(rr[a0]),return_error=float(err[a0]),source_sha=e['sha256']))
 for scope,flag in [('all',np.ones(len(k),bool)),('fixed',fixed[k]),('added',~fixed[k])]:
  rows.append(dict(date=e['date'],scope=scope,present=int(flag.sum()),traded=int((t&flag).sum()),price_match=int((m&flag).sum()),status_conflict=int(((t!=raw['valid'][i,k])&flag).sum()),known_st=int(((st[j,k]>=0)&flag).sum()),st=int(((st[j,k]==1)&flag).sum()),reference_pairs=int((known&flag).sum()),within10bp=int(((err<=.001)&flag).sum()),over5pp=int(((err>.05)&flag).sum()),patches=int((need&flag).sum()),outside=len(u) if scope=='all' else 0))
 if (j+1)%50==0:print('weekly audit',j+1,len(dates),flush=True)
P=pd.DataFrame(patch);P.to_csv(O/'reference_patches_local.csv',index=False);D=pd.DataFrame(outside);D.to_csv(O/'outside_local.csv',index=False);F=pd.DataFrame(rows);F.to_csv(O/'weekly_audit.csv',index=False)
for k,W in P.groupby('code_index'):
 change={int(x.day_index):float(x.new_ref) for x in W.itertuples()};ii=np.flatnonzero(raw['valid'][:,k]);fac=1.;last=None
 for i in ii:
  if seg[i,k]!=last:fac=1.;last=seg[i,k]
  if i in change:fac*=float(ref[i,k])/change[i];ref[i,k]=change[i]
  ADJ[i,k]*=fac;AO[i,k]*=fac
for x in P.itertuples():
 i=x.day_index;k=x.code_index;assert ref[i,k]==np.float32(x.new_ref)
 prev0=np.flatnonzero(raw['valid'][:i,k])
 if len(prev0) and seg[prev0[-1],k]==seg[i,k]:assert abs(ADJ[i,k]/ADJ[prev0[-1],k]-raw['close'][i,k]/x.new_ref)<2e-6
np.savez_compressed(O/'weekly.npz',codes=np.array(C),dates=np.array(dates.strftime('%Y-%m-%d'),dtype='U10'),fixed=fixed,present=present,trade=trade,st=st,price_match=match,**Y)
np.savez_compressed(O/'weekly_verified_adjusted.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),adj_close=ADJ,adj_open=AO,ref=ref,segment=seg)
S=F.groupby('scope').sum(numeric_only=True).reset_index();S.to_csv(O/'summary.csv',index=False);print(S.to_string(index=False));res=dict(dates=len(dates),codes=len(C),outside_rows=len(D),outside_codes=int(D.code.nunique()) if len(D) else 0,patches=len(P),raw_source_hash=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest(),weekly_sha=hashlib.sha256((O/'weekly.npz').read_bytes()).hexdigest(),adjusted_sha=hashlib.sha256((O/'weekly_verified_adjusted.npz').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)


