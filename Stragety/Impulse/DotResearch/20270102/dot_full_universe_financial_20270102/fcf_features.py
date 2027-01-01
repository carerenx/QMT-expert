from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_universe_financial_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(R/'dot_all_monthly_universe_20270102'/'monthly.npz');C=list(A['codes']);d=pd.DatetimeIndex(pd.to_datetime(A['dates']));cm={c:k for k,c in enumerate(C)};P=pq.read_table(O/'full_selected.parquet').to_pandas();assert len(P)==140472
# FN114 capital expenditure cash YTD, FN307 operating cash TTM. Use prior same-quarter and prior year-end only if actually announced before current.
P['prior_report']=P.report-pd.DateOffset(years=1);P['prior_year_end']=pd.to_datetime((P.report.dt.year-1).astype(str)+'-12-31')
prev=P[['instrument','report','announce','FN114']].rename(columns={'report':'prior_report','announce':'prior_announce','FN114':'prior_capex'});annual=P[['instrument','report','announce','FN114']].rename(columns={'report':'prior_year_end','announce':'annual_announce','FN114':'annual_capex'});P=P.merge(prev,on=['instrument','prior_report'],how='left',validate='many_to_one').merge(annual,on=['instrument','prior_year_end'],how='left',validate='many_to_one')
end=P.report.dt.month==12;known=(P.prior_announce<=P.announce)&(P.annual_announce<=P.announce)&(P.prior_capex>0)&(P.annual_capex>0)&(P.FN114>0);P['capex_ttm']=np.where(end&(P.FN114>0),P.FN114,np.where(known,P.FN114+P.annual_capex-P.prior_capex,np.nan));P['fcf']=P.FN307-P.capex_ttm;P['cfo']=P.FN307;P['profit']=P.FN308*1e4;P['book']=P.FN271-P.FN299;P['accrual']=(P.cfo-P.profit)/P.FN40;P['profitability']=P.profit/P.FN40;P['solv']=1-P.FN63/P.FN40;P['fcf_asset']=P.fcf/P.FN40;P['cfo_asset']=P.cfo/P.FN40
P['prev_q']=P.report-pd.offsets.QuarterEnd(1);prev=P[['instrument','report','announce','fcf','profit','cfo']].rename(columns={'report':'prev_q','announce':'prev_q_ann','fcf':'prev_fcf','profit':'prev_profit','cfo':'prev_cfo'})
P=P.merge(prev,on=['instrument','prev_q'],how='left',validate='many_to_one');P['persistent']=np.where((P.prev_q_ann<=P.announce)&np.isfinite(P.prev_fcf)&np.isfinite(P.prev_profit)&np.isfinite(P.prev_cfo),((P.prev_fcf>0)&(P.prev_profit>0)&(P.prev_cfo>0)&(P.fcf>0)&(P.profit>0)&(P.cfo>0)).astype(float),np.nan)
features=['fcf','cfo','book','accrual','profitability','solv','fcf_asset','cfo_asset','persistent'];P=P[(P.capex_ttm>=0)&(P.FN40>1e6)&(P.book>0)&np.isfinite(P[features]).all(axis=1)].copy();Z={k:np.full((len(d),len(C)),np.nan,np.float64) for k in features}
for c,W in P.groupby('instrument'):
 j=cm[c]
 for row in W.sort_values('report').itertuples():
  a=d.searchsorted(row.announce,side='right');e=d.searchsorted(row.report+pd.Timedelta(days=200),side='right')
  for k in features:Z[k][a:e,j]=getattr(row,k)
np.savez_compressed(O/'monthly_fcf.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),**Z)
S=P.groupby('report').agg(rows=('instrument','size'),codes=('instrument','nunique'),persistent=('persistent','mean'),fcf_positive=('fcf',lambda x:float((x>0).mean()))).reset_index();S.to_csv(O/'fcf_coverage.csv',index=False);res=dict(source=140472,records=len(P),codes=int(P.instrument.nunique()),added_codes=int(P[~P.fixed].instrument.nunique()),known_feature_rows=int(np.isfinite(Z['fcf']).sum()),positive_persistent_rows=int((Z['persistent']==1).sum()),matrix_sha=hashlib.sha256((O/'monthly_fcf.npz').read_bytes()).hexdigest());(O/'fcf_result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

