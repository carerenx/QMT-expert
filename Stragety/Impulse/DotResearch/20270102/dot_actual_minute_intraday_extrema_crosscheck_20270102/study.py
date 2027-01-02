from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
P=Path('research/dot_dynamic_constituent_independent_hf_20270102');M=json.loads((P/'source_manifest.json').read_text());D=pd.read_csv(P/'tdx_window_daily.csv').set_index(['symbol','date']);rows=[]
for m in M['files']:
 sym=m['code'];p=P/'windows'/(sym+'.parquet');assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==m['window_sha'];X=pd.read_parquet(p)
 for d,T in X.groupby('date'):
  if len(T)!=241 or (sym,d) not in D.index or not D.loc[sym,d].active:continue
  a=D.loc[sym,d];px=np.array([T.open.iloc[0],T.high.max(),T.low.min(),T.close.iloc[-1]]);b=np.array([a.open,a.high,a.low,a.close]);diff=px-b;rows.append(dict(symbol=sym,date=d,open_diff=diff[0],high_diff=diff[1],low_diff=diff[2],close_diff=diff[3],fields=' '.join(f for f,v in zip(['open','high','low','close'],diff) if abs(v)>.0051),volume_rel=abs(T.volume.sum()/a.volume-1),amount_rel=abs(T.turnover.sum()/a.amount-1),inward_range=diff[1]<=.0051 and diff[2]>=-.0051,high_missing=diff[1]<-.0051,low_missing=diff[2]>.0051))
Q=pd.DataFrame(rows);Q.to_csv(P/'ohlc_field_audit.csv',index=False);S=Q.groupby('fields',dropna=False).agg(days=('date','size'),inward=('inward_range','sum'),high_missing=('high_missing','sum'),low_missing=('low_missing','sum'),max_high_delta=('high_diff','max'),min_high_delta=('high_diff','min'),max_low_delta=('low_diff','max'),min_low_delta=('low_diff','min')).reset_index();S.to_csv(P/'ohlc_field_summary.csv',index=False);print(S.to_string(index=False),flush=True)
