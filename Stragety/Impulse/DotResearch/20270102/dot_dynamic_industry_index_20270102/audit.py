from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_industry_index_20270102';m=json.loads((O/'source_manifest.json').read_text(encoding='utf8'));assert len(m['files'])==87 and len(m['dates'])==29
a=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');C=list(a['codes']);d=pd.DatetimeIndex(pd.to_datetime(a['date'].astype(str),format='%Y%m%d'));cm={c:i for i,c in enumerate(C)}
kindmat={k:np.zeros((len(d),len(C)),np.int16) for k in ['industry','hs300','zz500']};valid=np.zeros((len(d),3),bool);prev={};aud=[];trans=[];qmap={}
for i,dd in enumerate(m['dates']):
 i0=d.searchsorted(dd,side='right');i1=d.searchsorted(m['dates'][i+1],side='right') if i+1<len(m['dates']) else len(d)
 lists={}
 for j,kind in enumerate(kindmat):
  p=O/'raw'/f'{kind}_{dd}.csv';e=next(e for e in m['files'] if e['kind']==kind and e['date']==dd);assert e['sha256']==hashlib.sha256(p.read_bytes()).hexdigest()
  q=pd.read_csv(p,dtype=str).fillna('');assert len(q)==e['rows'] and not q.code.duplicated().any() and (q.updateDate<=dd).all();q=q.set_index('code');qmap[dd,kind]=q
  k=set(q.index);mappable=k&set(C);previous=prev.get(kind);row=dict(date=dd,kind=kind,rows=len(q),mapped=len(mappable),update_dates=' '.join(sorted(q.updateDate.unique())),from_day=str(d[i0].date()) if i0<len(d) else '',to_day=str(d[i1-1].date()) if i0<i1 else '',overlap_previous=len(k&set(previous.index)) if previous is not None else None,entered=len(k-set(previous.index)) if previous is not None else None,left=len(set(previous.index)-k) if previous is not None else None)
  v=kindmat[kind];complete=len(q)==(300 if kind=='hs300' else 500) if kind!='industry' else True
  if kind=='industry':
   f=q.industry.str.extract(r'^([A-Z][0-9]{2})',expand=False).dropna();labels={z:1+i for i,z in enumerate(sorted(set(f)))}; # globally stable numeric labels from letter+digits
   labels={z:(ord(z[0])-64)*100+int(z[1:]) for z in f.unique()}
   row.update(classified=len(f),mapped_classified=len(set(f.index)&set(C)),categories=len(labels),changed_previous=0)
   if previous is not None:
    pf=previous.industry.str.extract(r'^([A-Z][0-9]{2})',expand=False).dropna();z=f.index.intersection(pf.index);row['changed_previous']=int((f.loc[z]!=pf.loc[z]).sum());trans.append(dict(date=dd,common_classified=len(z),changed=int((f.loc[z]!=pf.loc[z]).sum())))
   for c in set(f.index)&set(C):v[i0:i1,cm[c]]=labels[f[c]]
  else:
   for c in mappable:v[i0:i1,cm[c]]=1
   lists[kind]=k
  valid[i0:i1,j]=complete;row['complete']=complete;aud.append(row);prev[kind]=q
 assert not lists['hs300']&lists['zz500'],dd
A=pd.DataFrame(aud);A.to_csv(O/'snapshot_audit.csv',index=False);pd.DataFrame(trans).to_csv(O/'changes.csv',index=False)
I=kindmat['industry'];coverage=dict(dates=len(d),codes=len(C),source_snapshots=len(A),complete_hs300=int(A.query("kind=='hs300'").complete.sum()),complete_zz500=int(A.query("kind=='zz500'").complete.sum()),classified_stock_days=int((I>0).sum()),source_days_valid_csi500=int(valid[:,2].sum()),source_days_valid_csi300=int(valid[:,1].sum()))
base=qmap['2019-12-31','industry'].industry.str.extract(r'^([A-Z][0-9]{2})',expand=False).dropna();last=qmap['2026-12-31','industry'].industry.str.extract(r'^([A-Z][0-9]{2})',expand=False).dropna();z=base.index.intersection(last.index);coverage.update(common_classified_2019_2026=len(z),changed_2019_2026=int((base.loc[z]!=last.loc[z]).sum()))
np.savez_compressed(O/'asof_membership.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),valid=valid,**kindmat)
coverage['matrix_sha']=hashlib.sha256((O/'asof_membership.npz').read_bytes()).hexdigest();(O/'result.json').write_text(json.dumps(coverage,indent=2),encoding='utf8');print(coverage,flush=True);print(A[A.date.isin(['2019-12-31','2021-09-30','2026-12-31'])].to_string(index=False),flush=True)

