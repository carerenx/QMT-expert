from pathlib import Path
import pandas as pd,numpy as np,sys,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_working_capital_source_20270102';O.mkdir(exist_ok=True)
src=R/'dot_full_universe_financial_20270102'/'parse.py';s=src.read_text(encoding='utf8').split("# Validate old fixed rows")[0];s=s.replace("O=R/'dot_full_universe_financial_20270102'","O=R/'dot_working_capital_source_20270102'").replace("fields=[1,40,63,74,95,96,107,114,119,128,131,230,232,234,238,239,242,264,266,271,276,299,307,308,310,313,314,315,317,318,319,336]","fields=[1,8,9,10,11,17,21,40,41,43,44,52,54,55,56,63,74,95,107,238,295,296,305,306,307,308,309,314,319,336]")
exec(compile(s,'official_financial_source','exec'),globals());assert len(P)==140472
old=pq.read_table(R/'dot_fundamental_20270102'/'balance_sheet.parquet').to_pandas();old['instrument']=old.ts_code.str[-2:].str.lower()+'.'+old.ts_code.str[:6];old['report']=pd.to_datetime(old.end_date,format='%Y%m%d');old['ann']=pd.to_datetime(old.ann_date,format='%Y%m%d');old=old.sort_values(['instrument','report','ann']).drop_duplicates(['instrument','report'],keep='last');Q=P.merge(old,on=['instrument','report'],validate='one_to_one');res=[]
for a,b in [('FN8','money_cap'),('FN11','accounts_receiv'),('FN17','inventories')]:
 x=Q[Q[a].notna()&Q[b].notna()&(Q[b].abs()>1e-6)];d=abs(x[a]-x[b])/abs(x[b]);res.append(dict(field=a,old=b,pairs=len(x),within_0_1pct=int((d<=.001).sum()),within1pct=int((d<=.01).sum()),within10pct=int((d<=.1).sum()),median=float(d.median())))
S=pd.DataFrame(res);S.to_csv(O/'source_crosscheck.csv',index=False);print(S.to_string(index=False))
# Use actual combined receivables/payables where provided; separate components fallback only when positive. Zero may be missing.
P['receivables']=np.where(P.FN296>0,P.FN296,np.where((P.FN10>=0)&(P.FN11>=0)&(P.FN10+P.FN11>0),P.FN10+P.FN11,np.nan))
P['payables']=np.where(P.FN295>0,P.FN295,np.where((P.FN43>=0)&(P.FN44>=0)&(P.FN43+P.FN44>0),P.FN43+P.FN44,np.nan))
P['cash_ratio']=P.FN8/P.FN54;P['net_st_cash']=(P.FN8-P.FN41-P.FN52)/P.FN40;P['nwc']=P.receivables+P.FN17-P.payables;P['nwc_asset']=P.nwc/P.FN40;P['profit']=P.FN308*1e4/P.FN40;P['cfo']=P.FN307/P.FN40;P['revenue']=P.FN319*1e4
P['prior_report']=P.report-pd.DateOffset(years=1);K=P[['instrument','report','announce','FN40','cash_ratio','net_st_cash','nwc','revenue']].rename(columns={'report':'prior_report','announce':'prior_ann','FN40':'prior_assets','cash_ratio':'prior_cash_ratio','net_st_cash':'prior_net_st_cash','nwc':'prior_nwc','revenue':'prior_revenue'});P=P.merge(K,on=['instrument','prior_report'],how='left',validate='many_to_one')
P['change_cash']=P.net_st_cash-P.prior_net_st_cash;P['release_wc']=(P.prior_nwc-P.nwc)/P.prior_assets;P['sales_growth']=P.revenue/P.prior_revenue-1;P['coverage_change']=P.cash_ratio-P.prior_cash_ratio
fields=['cash_ratio','net_st_cash','nwc_asset','profit','cfo','change_cash','release_wc','sales_growth','coverage_change'];q=P[(P.prior_ann<=P.announce)&(P.FN40>1e6)&(P.prior_assets>1e6)&(P.FN8>0)&(P.FN21>0)&(P.FN54>0)&(P.FN41>=0)&(P.FN52>=0)&(P.FN17>=0)&(P.FN63>0)&(P.receivables>0)&(P.payables>0)&(P.revenue>1e5)&(P.prior_revenue>1e5)&np.isfinite(P[fields]).all(axis=1)].copy()
U=np.load(R/'dot_all_monthly_universe_20270102'/'monthly.npz');C=list(U['codes']);d=pd.DatetimeIndex(pd.to_datetime(U['dates']));cm={c:i for i,c in enumerate(C)};Z={k:np.full((len(d),len(C)),np.nan) for k in fields};report=np.zeros((len(d),len(C)),np.int32)
for c,W in q.groupby('instrument'):
 j=cm[c]
 for row in W.sort_values('report').itertuples():
  a=d.searchsorted(row.announce,side='right');e=d.searchsorted(row.report+pd.Timedelta(days=200),side='right')
  if a>=e:continue
  for k in fields:Z[k][a:e,j]=getattr(row,k)
  report[a:e,j]=int(row.report.strftime('%Y%m%d'))
np.savez_compressed(O/'monthly_working_capital.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),report=report,**Z)
Q=q.groupby('report').agg(records=('instrument','size'),codes=('instrument','nunique'),cash_improve=('change_cash',lambda x:float((x>0).mean())),release=('release_wc',lambda x:float((x>0).mean()))).reset_index();Q.to_csv(O/'coverage.csv',index=False)
res=dict(source_rows=140472,valid_rows=len(q),codes=int(q.instrument.nunique()),added=int(q[~q.fixed].instrument.nunique()),monthly_features=int((report>0).sum()),source_sha=hashlib.sha256((O/'full_selected.parquet').read_bytes()).hexdigest(),matrix_sha=hashlib.sha256((O/'monthly_working_capital.npz').read_bytes()).hexdigest(),definitions='TDX official FN8 cash, FN54 current liabilities, FN41+FN52 short funding/one-year noncurrent liability, FN295/296 combined payables/receivables, FN17 inventory; FN319 sales TTM, FN314 actual disclosure')
(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

