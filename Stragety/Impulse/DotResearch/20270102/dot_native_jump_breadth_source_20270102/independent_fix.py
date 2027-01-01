from pathlib import Path
import pandas as pd,numpy as np,sys,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_jump_breadth_source_20270102';F=pd.read_csv(O/'features.csv');ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'];E=pd.read_csv(R/'dot_pulse_breadth_2020_extra_20270102'/'events.csv');E=E[E['mode']=='jump'].copy();E['date']=pd.to_datetime(E.start.astype(str),format='%Y%m%d').dt.strftime('%Y-%m-%d')
for h in [20,60,120]:E[f'etf{h}']=etf.adj.pct_change(h).reindex(pd.to_datetime(E.prior)).to_numpy()
# Native qualified dates: use prior actual ETF trend; 2020: use extra out-of-time raw trigger dates with sufficient lookback.
out=[];T=[]
for key,name in [('qualified','dot_jump_stock_participation_20270102'),('2020','dot_actual_breadth_2020_minute_budget_20270102')]:
 P=pd.read_csv(R/name/'rounds.csv');P=P[(P.variant=='base')&(P.pressure=='strict')&(P.hold==3)]
 if 'capital' in P:P=P[P.capital==50000]
 P=P.merge((F if key=='qualified' else E)[['date','etf20','etf60','etf120']],left_on='start',right_on='date',validate='many_to_one')
 for group,W in [('original',P[P.group=='original']),('external',P[P.group!='original'])]:
  Q=W.groupby('date').agg(ret=('ret_mark','mean'),etf60=('etf60','first'),etf120=('etf120','first'),paths=('ret_mark','size'),settled=('settled','sum')).reset_index()
  Q['scope']=group;Q['sample']=key;T.append(Q)
  for h in [60,120]:
   Z=Q[Q[f'etf{h}'].notna()].copy()
   for per,V in [('all',Z),('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01'])]:
    if V.empty:continue
    flag=V[f'etf{h}']>0;y=V.loc[flag,'ret'];d=V.ret*(flag-flag.mean())
    out.append(dict(sample=key,scope=group,h=h,period=per,dates=len(V),kept=int(flag.sum()),full=V.ret.mean(),kept_mean=y.mean(),same_risk=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,selected_trim3=np.sort(y)[:-3].mean() if len(y)>3 else np.nan))
pd.concat(T).to_csv(O/'independent_event_aggregate.csv',index=False);pd.DataFrame(out).to_csv(O/'independent_summary.csv',index=False);print(pd.DataFrame(out).to_string(index=False,float_format=lambda z:f'{z:.4f}'))

