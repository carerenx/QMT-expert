from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_minute_probe_20270102';Q=pd.read_csv(O/'510300_2026-08-07_2026-12-31.csv',parse_dates=['time','date'])
j=json.loads((R/'dot_sina_15m_source_20270102'/'raw'/'sh510300.json').read_text(encoding='utf8'));B=pd.DataFrame(json.loads(j["body"]));B['time']=pd.to_datetime(B.day);B['close']=B.close.astype(float);M=Q[['time','close']].merge(B[['time','close']],on='time',suffixes=('_ths','_other'),validate='one_to_one');M['date']=M.time.dt.date;M['abs_diff']=abs(M.close_ths-M.close_other);M['exact']=M.abs_diff<.00051
S=M.groupby('date').agg(endpoints=('time','size'),exact=('exact','sum'),max_diff=('abs_diff','max')).reset_index();S.to_csv(O/'cross_15m_audit.csv',index=False);Z=M[M.time.dt.strftime('%H:%M')=='10:00'];Z.to_csv(O/'cross_15m_ten.csv',index=False)
print('15m total',len(M),'exact',M.exact.sum(),'10am',len(Z),'exact',Z.exact.sum(),'max',Z.abs_diff.max());print(Z[(Z.date.astype(str).isin(['2026-11-19','2026-11-30','2026-12-01']))].to_string(index=False),flush=True)


