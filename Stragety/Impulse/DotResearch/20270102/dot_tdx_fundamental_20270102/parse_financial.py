from pathlib import Path
import pandas as pd,numpy as np,struct,json,hashlib,sys,zlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_fundamental_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq,pyarrow as pa
meta=json.loads((O/'financial_source.json').read_text());files=[x for x in meta['files'] if x['name'].endswith('.dat')];assert len(files)==31
codes=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz')['codes'];code_map={c[3:]:str(c) for c in codes};assert len(code_map)==4422
fields=[1,2,4,6,7,8,17,21,35,40,54,63,64,69,72,73,74,75,86,95,96,107,114,206,210,230,231,232,233,234,238,239,242,243,244,245,246,247,249,251,253,255,257,259,261,263,264,265,266,267,271,276,281,283,284,307,308,309,314,319,329,336]
out=[];aud=[]
for f in files:
 p=O/f['name'];b=p.read_bytes();assert len(b)==f['size'] and hashlib.sha256(b).hexdigest()==f['sha256'] and zlib.crc32(b)&0xffffffff==f['crc']
 h=struct.unpack_from('<hIHIII',b);version,date,n,item,sz,last=h;assert version==1 and date==int(p.stem[4:]) and sz%4==0 and sz//4>=max(fields)
 ix=[];names=[];flags=[]
 for i in range(n):
  c,flag,off=struct.unpack_from('<6scI',b,20+11*i);c=c.decode('ascii');assert len(c)==6 and c.isdigit();ix.append(off);names.append(c);flags.append(flag.hex())
 assert ix==list(range(20+11*n,20+11*n+n*sz,sz)) and ix[-1]+sz==len(b)
 W=np.frombuffer(b,dtype='<f4',count=n*(sz//4),offset=20+11*n).reshape(n,-1);z=pd.DataFrame(W[:,np.array(fields)-1],columns=[f'FN{i}' for i in fields]);z['code']=names;z['instrument']=z.code.map(code_map);z['report']=pd.Timestamp(str(date));ambiguous=z.code.duplicated(keep=False)
 a=z.FN314.to_numpy(dtype=float);good=np.isfinite(a)&(a>=190101)&(a<=261231)&(np.abs(a-np.round(a))<.001)
 ann=pd.Series(pd.NaT,index=z.index,dtype='datetime64[ns]');ann.loc[good]=pd.to_datetime(pd.Series(a[good].astype(int)+20000000,index=z.index[good]).astype(str),format='%Y%m%d',errors='coerce')
 z['announce']=ann
 valid=(z.announce>=z.report)&(z.announce<=pd.Timestamp('2026-12-31'))&(z.FN40>0)&(z.FN238>0)&z.instrument.notna()&~ambiguous
 q=z[valid].copy();delay=(q.announce-q.report).dt.days
 aud.append(dict(report=str(z.report.iloc[0].date()),rows=n,field_count=sz//4,mapped=int(z.instrument.notna().sum()),valid=int(valid.sum()),delay_median=float(delay.median()),delay_max=int(delay.max()),missing_date=int((z.instrument.notna()&z.announce.isna()).sum()),before_report=int((z.instrument.notna()&(z.announce<z.report)).sum()),assetzero=int((z.instrument.notna()&(z.FN40<=0)).sum()),ambiguous_rows=int(ambiguous.sum()),ambiguous_mapped=int((ambiguous&z.instrument.notna()).sum()),flags=str(sorted(set(flags)))))
 out.append(q)
P=pd.concat(out,ignore_index=True);assert not P.duplicated(['instrument','report']).any()
P['ts_code']=P.instrument.str[3:]+'.'+P.instrument.str[:2].str.upper()
pq.write_table(pa.Table.from_pandas(P,preserve_index=False),O/'financial_selected.parquet',compression='zstd')
pd.DataFrame(aud).to_csv(O/'parse_coverage.csv',index=False)
# Cross-source values for old public dataset. Match latest source revision and actual first/latest old date.
old=R/'dot_fundamental_20270102';metrics=[]
for table,cols in [('profit_sheet',{'n_income':'FN95','revenue':'FN74','basic_eps':'FN1'}),('balance_sheet',{'total_assets':'FN40','total_liab':'FN63','total_hldr_eqy_exc_min_int':'FN271'}),('cash_flow',{'n_cashflow_act':'FN107'})]:
 f=old/(table+'.parquet');names=pq.ParquetFile(f).schema_arrow.names;needed=['ts_code','ann_date','end_date']+(['f_ann_date'] if 'f_ann_date' in names else [])+list(cols)
 Q=pq.read_table(f,columns=needed).to_pandas();Q['report']=pd.to_datetime(Q.end_date,format='%Y%m%d');Q['ann']=pd.to_datetime(Q.ann_date,format='%Y%m%d')
 Q['pub']=Q.ann
 if 'f_ann_date' in Q:Q['pub']=pd.concat([Q.ann,pd.to_datetime(Q.f_ann_date,format='%Y%m%d')],axis=1).max(axis=1)
 first=Q.groupby(['ts_code','report']).pub.min().rename('first').reset_index();last=Q.sort_values(['ts_code','report','pub']).drop_duplicates(['ts_code','report'],keep='last').merge(first,on=['ts_code','report'])
 Z=P.merge(last[['ts_code','report','ann','pub','first']+list(cols)],on=['ts_code','report'])
 date_diff=(Z.announce-Z.pub).dt.days
 metrics.append(dict(table=table,field='announcement',pairs=len(Z),exact_latest=int((date_diff==0).sum()),within1day_latest=int((date_diff.abs()<=1).sum()),equal_first=int((Z.announce==Z['first']).sum()),median_abs_days=float(date_diff.abs().median())))
 for a,b in cols.items():
  m=np.isfinite(Z[a])&np.isfinite(Z[b])&(Z[a].abs()>1e-9);diff=(Z.loc[m,b]-Z.loc[m,a]).abs()/Z.loc[m,a].abs()
  metrics.append(dict(table=table,field=a,pairs=len(diff),within_0_1pct=int((diff<=.001).sum()),within1pct=int((diff<=.01).sum()),within10pct=int((diff<=.10).sum()),median_relative=float(diff.median())))
pd.DataFrame(metrics).to_csv(O/'cross_source.csv',index=False)
latest=P[P.report==pd.Timestamp('2026-09-30')]
audit=dict(rows=len(P),stocks=P.instrument.nunique(),quarters=len(aud),latest_rows=len(latest),latest_announce=str(P.announce.max().date()),latest_quarter=str(P.report.max().date()),latest_announcement_missing=int(pd.DataFrame(aud).iloc[-1].missing_date),selected_sha=hashlib.sha256((O/'financial_selected.parquet').read_bytes()).hexdigest(),announcement_date='FN314 YYMMDD, use following trading session; corrections/revisions not fully PIT',source_manifest_sha=hashlib.sha256((O/'financial_source.json').read_bytes()).hexdigest())
(O/'parse_result.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True);print(pd.DataFrame(aud).tail(8).to_string(index=False));print(pd.DataFrame(metrics).to_string(index=False))
