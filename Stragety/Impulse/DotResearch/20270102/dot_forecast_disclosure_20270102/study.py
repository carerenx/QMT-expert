from pathlib import Path
import pandas as pd,numpy as np,struct,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_forecast_disclosure_20270102';O.mkdir(exist_ok=True);F=R/'dot_tdx_fundamental_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq,pyarrow as pa
meta=json.loads((F/'financial_source.json').read_text());files=[x for x in meta['files'] if x['name'].endswith('.dat')];codes=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz')['codes'];C={c[3:]:str(c) for c in codes}
fields=[285,286,287,288,289,290,291,292,293,294,313,314,315,317,318,330,331,332,333,334,335,340,341,342,343]
out=[];audit=[]
for f in files:
 b=(F/f['name']).read_bytes();assert hashlib.sha256(b).hexdigest()==f['sha256']
 h=struct.unpack_from('<hIHIII',b);n=h[2];size=h[4];names=[];ix=[]
 for i in range(n):
  c,flag,off=struct.unpack_from('<6scI',b,20+i*11);names.append(c.decode());ix.append(off)
 assert ix==list(range(20+11*n,20+11*n+n*size,size))
 W=np.frombuffer(b,dtype='<f4',count=n*size//4,offset=20+11*n).reshape(n,-1);Q=pd.DataFrame(W[:,np.array(fields)-1],columns=[f'FN{x}' for x in fields]);Q['code']=names
 Q=Q[~Q.code.duplicated(keep=False)&Q.code.isin(C)].copy();Q['instrument']=Q.code.map(C);Q['report']=pd.Timestamp(str(h[1]));Q['target']=Q.report+pd.offsets.QuarterEnd(1)
 for field,k in [('FN313','forecast_date'),('FN314','current_announce'),('FN315','flash_date')]:
  a=Q[field].to_numpy(dtype=float);g=np.isfinite(a)&(a>=190101)&(a<=261231)&(np.abs(a-np.round(a))<.001)
  day=pd.Series(pd.NaT,index=Q.index,dtype='datetime64[ns]');day.loc[g]=pd.to_datetime(pd.Series(a[g].astype(int)+20000000,index=Q.index[g]).astype(str),format='%Y%m%d',errors='coerce');Q[k]=day
 fvalid=Q.forecast_date.notna()&(Q.forecast_date>=Q.report)&(Q.forecast_date<=Q.target+pd.Timedelta(days=180))&np.isfinite(Q.FN317)&np.isfinite(Q.FN318)&(Q.FN317<=Q.FN318)&((Q.FN317!=0)|(Q.FN318!=0))
 svalid=Q.flash_date.notna()&(Q.flash_date>=Q.report)&(Q.flash_date<=Q.target+pd.Timedelta(days=180))&np.isfinite(Q.FN287)&(Q.FN287!=0)
 Q['forecast_valid']=fvalid;Q['flash_valid']=svalid
 audit.append(dict(report=str(Q.report.iloc[0].date()),target=str(Q.target.iloc[0].date()),mapped=len(Q),forecast_date=int(Q.forecast_date.notna().sum()),forecast_valid=int(fvalid.sum()),flash_date=int(Q.flash_date.notna().sum()),flash_valid=int(svalid.sum())))
 out.append(Q[fvalid|svalid])
P=pd.concat(out,ignore_index=True);assert not P.duplicated(['instrument','target']).any()
A=pq.read_table(F/'financial_selected.parquet',columns=['instrument','report','announce','FN96','FN206','FN40','FN74']).to_pandas().rename(columns={'report':'target','announce':'actual_announce','FN96':'actual_profit','FN206':'actual_deduct','FN40':'actual_assets','FN74':'actual_revenue'})
Z=P.merge(A,on=['instrument','target'],how='left',validate='one_to_one')
# Actual subsequent report columns strictly audit-only, not written to signal data.
f=Z[Z.forecast_valid&Z.actual_announce.notna()];s=Z[Z.flash_valid&Z.actual_announce.notna()]
lo=f.FN317*1e4;hi=f.FN318*1e4;actual=f.actual_profit
fpre=f.forecast_date<=f.actual_announce;spre=s.flash_date<=s.actual_announce
d=(s.FN287-s.actual_profit).abs()/s.actual_profit.abs().replace(0,np.nan);d2=(s.FN287*1e4-s.actual_profit).abs()/s.actual_profit.abs().replace(0,np.nan)
audit2=dict(signal_rows=len(P),forecast=int(P.forecast_valid.sum()),flash=int(P.flash_valid.sum()),forecast_with_target=len(f),forecast_before_or_same_actual=int(fpre.sum()),forecast_equal_actual=int((f.forecast_date==f.actual_announce).sum()),forecast_inside_actual_range=int(((actual>=lo)&(actual<=hi)).sum()),forecast_inside_range_pre_actual=int(((actual>=lo)&(actual<=hi)&fpre).sum()),flash_with_actual=len(s),flash_before_or_same=int(spre.sum()),flash_equal_actual=int((s.flash_date==s.actual_announce).sum()),flash_median_rel_if_yuan=float(d.median()),flash_median_rel_if_wanyuan=float(d2.median()),flash_within1pct_yuan=int((d<=.01).sum()),flash_within1pct_wanyuan=int((d2<=.01).sum()))
pd.DataFrame(audit).to_csv(O/'source_coverage.csv',index=False);(O/'audit.json').write_text(json.dumps(audit2,indent=2));pq.write_table(pa.Table.from_pandas(P,preserve_index=False),O/'forecast_signals.parquet',compression='zstd')
# Fixed latest samples purely for verification with primary announcements. No outcome screening.
p=P[P.forecast_valid&(P.forecast_date>='2026-01-01')].sort_values(['forecast_date','instrument'])
sample=p.iloc[np.linspace(0,len(p)-1,6,dtype=int)][['instrument','target','forecast_date','FN317','FN318','FN285','FN286']] if len(p)>=6 else p
sample.to_csv(O/'verification_sample_local.csv',index=False)
print(audit2,flush=True);print(pd.DataFrame(audit).tail(8).to_string(index=False));print(sample.to_string(index=False))
