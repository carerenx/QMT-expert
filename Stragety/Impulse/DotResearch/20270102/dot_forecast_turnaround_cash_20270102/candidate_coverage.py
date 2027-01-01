from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_forecast_event_state_20270102';OUT=R/'dot_forecast_turnaround_cash_20270102';OUT.mkdir(exist_ok=True)
s=(SRC/'study.py').read_text(encoding='utf8').split('for h in [5,12,20]:')[0]
exec(compile(s,'frozen_event_preselection','exec'),globals());O=R/'dot_forecast_turnaround_cash_20270102'
rows=[]
for z in E.itertuples():
 if z.kind!='forecast' or z.category!='turnaround' or d[z.j]>pd.Timestamp('2026-08-06'):continue
 j=z.j;k=z.k;g=G[k];p=eligible[j]&(G!=g)&np.isfinite(r20[j])
 if p.sum()<300:continue
 bb=float((r20[j,p]>0).mean());e=er20[j];r=r1[j,k]-er1[j]
 if not(e<0 and bb<=.4 and r>=.01):continue
 rows.append(dict(stock=C[k],date=str(d[j].date()),announcement=z.announcement,impact=z.impact,reaction=r,group=g))
A=pd.DataFrame(rows);Q0=pd.read_csv(R/'dot_forecast_event_state_20270102'/'paths.csv');Q0=Q0[(Q0.h==12)&(Q0.kind=='forecast')&(Q0.category=='turnaround')&(Q0.state=='bear')&(Q0.reaction=='positive')&(Q0.date<='2026-08-06')];A=A.merge(Q0[['stock','date','matched_stock']],on=['stock','date'],how='left',validate='one_to_one');A.to_csv(O/'all_candidate_events_local.csv',index=False)
print('full candidate',len(A),'dates',A.date.nunique(),'matched',A.matched_stock.notna().sum(),'missing',A[A.matched_stock.isna()][['stock','date']].to_string(index=False))
(O/'candidate_coverage.json').write_text(json.dumps(dict(all_events=len(A),matched=int(A.matched_stock.notna().sum()),dates=A.date.nunique(),matched_dates=A[A.matched_stock.notna()].date.nunique()),indent=2))
