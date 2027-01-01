from pathlib import Path
import pandas as pd,numpy as np,struct,json,hashlib,sys,zlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_universe_financial_20270102';O.mkdir(exist_ok=True);F=R/'dot_tdx_fundamental_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq,pyarrow as pa
meta=json.loads((F/'financial_source.json').read_text());files=[x for x in meta['files'] if x['name'].endswith('.dat')];assert len(files)==31
A=np.load(R/'dot_all_monthly_universe_20270102'/'monthly.npz');C=list(A['codes']);fixed=dict(zip(C,A['fixed']));m={c[3:]:str(c) for c in C};assert len(m)==len(C)==5457
fields=[1,40,63,74,95,96,107,114,119,128,131,230,232,234,238,239,242,264,266,271,276,299,307,308,310,313,314,315,317,318,319,336];out=[];audit=[]
for f in files:
 p=F/f['name'];b=p.read_bytes();assert len(b)==f['size'] and hashlib.sha256(b).hexdigest()==f['sha256'] and zlib.crc32(b)&0xffffffff==f['crc'];version,date,n,item,sz,last=struct.unpack_from('<hIHIII',b);assert version==1 and date==int(p.stem[4:]) and sz%4==0 and sz//4>=max(fields)
 ix=[];names=[]
 for i in range(n):
  c,flag,off=struct.unpack_from('<6scI',b,20+11*i);names.append(c.decode('ascii'));ix.append(off)
 assert ix==list(range(20+11*n,20+11*n+n*sz,sz)) and ix[-1]+sz==len(b)
 W=np.frombuffer(b,dtype='<f4',count=n*(sz//4),offset=20+11*n).reshape(n,-1);z=pd.DataFrame(W[:,np.array(fields)-1],columns=[f'FN{i}' for i in fields]);z['code']=names;z['instrument']=z.code.map(m);z['report']=pd.Timestamp(str(date));ambiguous=z.code.duplicated(keep=False);a=z.FN314.to_numpy(float);good=np.isfinite(a)&(a>=190101)&(a<=261231)&(abs(a-np.round(a))<.001)
 ann=pd.Series(pd.NaT,index=z.index,dtype='datetime64[ns]');ann.loc[good]=pd.to_datetime(pd.Series(a[good].astype(int)+20000000,index=z.index[good]).astype(str),format='%Y%m%d',errors='coerce');z['announce']=ann;valid=(z.announce>=z.report)&(z.announce<=pd.Timestamp('2026-12-31'))&(z.FN40>0)&(z.FN238>0)&z.instrument.notna()&~ambiguous;q=z[valid].copy();q['fixed']=q.instrument.map(fixed)
 out.append(q);audit.append(dict(report=str(z.report.iloc[0].date()),source_rows=n,mapped=z.instrument.notna().sum(),valid=len(q),fixed=int(q.fixed.sum()),added=int((~q.fixed).sum()),ambiguous=int((ambiguous&z.instrument.notna()).sum()),missing_ann=int((z.instrument.notna()&z.announce.isna()).sum())))
P=pd.concat(out,ignore_index=True);assert not P.duplicated(['instrument','report']).any();pq.write_table(pa.Table.from_pandas(P,preserve_index=False),O/'full_selected.parquet',compression='zstd');pd.DataFrame(audit).to_csv(O/'quarter_coverage.csv',index=False)
# Validate old fixed rows exactly in unchanged original source; no new interpretations of numerical fields.
old=pq.read_table(F/'financial_selected.parquet',columns=['instrument','report','announce','FN40','FN63','FN96','FN107','FN307','FN308']).to_pandas();J=P.merge(old,on=['instrument','report'],suffixes=('_full','_old'),validate='one_to_one');fields0=['FN40','FN63','FN96','FN107','FN307','FN308','announce'];stats={k:int((J[k+'_full']==J[k+'_old']).sum()) for k in fields0};latest=P[P.report=='2026-09-30'];res=dict(rows=len(P),codes=int(P.instrument.nunique()),fixed_rows=int(P.fixed.sum()),added_rows=int((~P.fixed).sum()),added_codes=int(P[~P.fixed].instrument.nunique()),quarter_count=len(files),latest_rows=len(latest),last_announcement=str(P.announce.max().date()),common_rows=len(J),exact=stats,source_sha=hashlib.sha256((F/'financial_source.json').read_bytes()).hexdigest(),result_sha=hashlib.sha256((O/'full_selected.parquet').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

