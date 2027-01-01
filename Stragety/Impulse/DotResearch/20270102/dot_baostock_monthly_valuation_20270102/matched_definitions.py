from pathlib import Path
import pandas as pd,numpy as np,struct,json,hashlib,sys,zlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_monthly_valuation_20270102';F=R/'dot_tdx_fundamental_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq,pyarrow as pa
meta=json.loads((F/'financial_source.json').read_text());files=[x for x in meta['files'] if x['name'].endswith('.dat')];assert len(files)==31
A=np.load(O/'monthly_actual.npz');C=list(A['codes']);cm={c[3:]:str(c) for c in C};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));assert len(d)==84
fields=[40,131,238,271,299,307,308,310,314,319];out=[]
for f in files:
 p=F/f['name'];b=p.read_bytes();assert len(b)==f['size'] and hashlib.sha256(b).hexdigest()==f['sha256'] and zlib.crc32(b)&0xffffffff==f['crc']
 version,date,n,item,sz,last=struct.unpack_from('<hIHIII',b);assert version==1 and date==int(p.stem[4:]) and sz%4==0 and sz//4>=max(fields)
 ix=[];names=[]
 for i in range(n):
  c,flag,off=struct.unpack_from('<6scI',b,20+11*i);names.append(c.decode('ascii'));ix.append(off)
 assert ix==list(range(20+11*n,20+11*n+n*sz,sz)) and ix[-1]+sz==len(b)
 W=np.frombuffer(b,dtype='<f4',count=n*(sz//4),offset=20+11*n).reshape(n,-1);z=pd.DataFrame(W[:,np.array(fields)-1],columns=[f'FN{i}' for i in fields]);z['instrument']=pd.Series(names).map(cm);z['report']=pd.Timestamp(str(date));ambiguous=pd.Series(names).duplicated(keep=False)
 a=z.FN314.to_numpy(float);good=np.isfinite(a)&(a>=190101)&(a<=261231)&(abs(a-np.round(a))<.001);ann=pd.Series(pd.NaT,index=z.index,dtype='datetime64[ns]');ann.loc[good]=pd.to_datetime(pd.Series(a[good].astype(int)+20000000,index=z.index[good]).astype(str),format='%Y%m%d',errors='coerce');z['announce']=ann
 valid=(z.announce>=z.report)&(z.announce<=pd.Timestamp('2026-12-31'))&(z.FN40>0)&(z.FN238>0)&z.instrument.notna()&~ambiguous;out.append(z[valid])
P=pd.concat(out,ignore_index=True);assert len(P)==114164 and not P.duplicated(['instrument','report']).any()
K={c:i for i,c in enumerate(C)};Z={k:np.full((len(d),len(C)),np.nan) for k in ['book','cfo','ncf','earnings','revenue','shares']}
for c,W in P.groupby('instrument'):
 k=K[c]
 for row in W.sort_values('report').itertuples():
  a=d.searchsorted(row.announce,side='right');e=d.searchsorted(row.report+pd.Timedelta(days=200),side='right')
  if e<=a:continue
  for key,val in [('book',row.FN271-row.FN299),('cfo',row.FN307),('ncf',row.FN310*1e4),('earnings',row.FN308*1e4),('revenue',row.FN319*1e4),('shares',row.FN238)]:Z[key][a:e,k]=val
np.savez_compressed(O/'monthly_financial_matched.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),**Z)
old=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');od=pd.DatetimeIndex(pd.to_datetime(old['dates']));cap=np.full((len(d),len(C)),np.nan);pos=od.get_indexer(d);ok=pos>=0;cap[ok]=A['close'][ok]*old['total'][pos[ok]];cap2=A['close']*Z['shares'];rows=[]
for k,field in [('book','pb'),('ncf','pcf'),('cfo','pcf'),('earnings','pe'),('revenue','ps')]:
 a=A[field];y=np.divide(1,a,out=np.full(a.shape,np.nan),where=a!=0)
 for capname,v in [('lagged_total',cap),('quarter_total',cap2)]:
  val=Z[k]/v;m=np.isfinite(y)&np.isfinite(val)&(np.abs(val)>1e-8)&(np.abs(y)>1e-8)&(v>0)&A['quality'];err=np.abs(y[m]/val[m]-1);rows.append(dict(field=k,provider_ratio=field,cap=capname,pairs=int(m.sum()),within1pct=int((err<=.01).sum()),within10pct=int((err<=.1).sum()),sign_match=int((np.sign(y[m])==np.sign(val[m])).sum()),median=float(np.median(err))))
S=pd.DataFrame(rows);S.to_csv(O/'matched_definition_audit.csv',index=False);print(S.to_string(index=False,float_format=lambda x:f'{x:.5f}'));(O/'definition_result.json').write_text(json.dumps(dict(rows=len(P),source_manifest_sha=hashlib.sha256((F/'financial_source.json').read_bytes()).hexdigest(),matched_matrix_sha=hashlib.sha256((O/'monthly_financial_matched.npz').read_bytes()).hexdigest(),bao_document='https://baostock.com/mainContent?file=DailyUpdates.md',tdx_document='https://help.tdx.com.cn/quant/docs/markdown/TdxQuant.md/mindoc-1h10m001ic888.html'),indent=2))

