from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_regime_duration_transition_20270102';P=pd.read_csv(O/'paths.csv');P['date']=pd.to_datetime(P.date);raw=[]
for (st,h,pol),W in P.groupby(['state','h','policy']):
 Q=W.groupby('date')[['net','etf']].mean().reset_index();Q['episode']=(Q.date.diff().dt.days.fillna(999)>7).cumsum();E=Q.groupby('episode').agg(date=('date','min'),net=('net','mean'),etf=('etf','mean')).reset_index();E['alpha']=E.net-E.etf
 for per,V in [('early',E[E.date<'2024-01-01']),('recent',E[(E.date>='2024-01-01')&(E.date<='2026-08-06')]),('all',E)]:
  if V.empty:continue
  a=V.alpha.to_numpy();raw.append(dict(state=st,h=h,policy=pol,period=per,episodes=len(V),net=V.net.mean(),etf=V.etf.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,net_trim3=np.sort(V.net)[:-3].mean() if len(a)>3 else np.nan))
S=pd.DataFrame(raw);S.to_csv(O/'episode_summary.csv',index=False);print(S.query("state=='long_bear_exit' and h==20").to_string(index=False))
