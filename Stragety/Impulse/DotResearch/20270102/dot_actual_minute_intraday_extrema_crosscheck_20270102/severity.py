from pathlib import Path
import pandas as pd,numpy as np,json
P=Path('research/dot_dynamic_constituent_independent_hf_20270102');O=Path('research/dot_actual_minute_intraday_extrema_crosscheck_20270102')
A=pd.read_csv(P/'ohlc_field_audit.csv').fillna({'fields':''});D=pd.read_csv(P/'tdx_window_daily.csv');T=A.merge(D[['symbol','date','high','low','reference']],on=['symbol','date']);T['actual_range']=(T.high-T.low)/T.reference;T['missing']=(T.fields!='');T['year']=T.date.str[:4];T['under_range_pp']=(np.maximum(0,-T.high_diff)+np.maximum(0,T.low_diff))/T.reference*100
T.to_csv(O/'field_daily.csv',index=False);out=[]
for per,V in [('all',T)]+list(T.groupby('year')):
 for k,W in V.groupby('missing'):
  out.append(dict(period=per,mismatch=bool(k),days=len(W),mean_range=W.actual_range.mean(),median_range=W.actual_range.median(),mean_omitted_range_pp=W.under_range_pp.mean(),max_omitted_range_pp=W.under_range_pp.max(),vol_match=int((W.volume_rel<=.01).sum()),amt_match=int((W.amount_rel<=.01).sum())))
pd.DataFrame(out).to_csv(O/'severity_summary.csv',index=False)
s=dict(stock_days=len(T),price_extrema_disagreements=int(T.missing.sum()),all_inward=int(T.inward_range.sum()),open_disputes=int((T.open_diff.abs()>.0051).sum()),close_disputes=int((T.close_diff.abs()>.0051).sum()),max_omitted_range_pp=float(T.under_range_pp.max()),volume_1pct=int((T.volume_rel<=.01).sum()),amount_1pct=int((T.amount_rel<=.01).sum()));(O/'result.json').write_text(json.dumps(s,indent=2))
