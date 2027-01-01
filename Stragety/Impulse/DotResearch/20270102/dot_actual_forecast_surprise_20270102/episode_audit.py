from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_forecast_surprise_20270102';P=pd.read_csv(O/'paths_local.csv');P['date']=pd.to_datetime(P.date);X=[]
for scope,V in [('matched_any',P[P.match!='none']),('matched_exact',P[P.match=='industry'])]:
 for (h,cat),W in V.groupby(['h','category']):
  for period,Z in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
   if Z.empty:continue
   for f,S in [('all',Z)]+list(Z.groupby('state'))+[(f'{a}_{b}',U) for (a,b),U in Z.groupby(['state','reaction'])]:
    D=S.groupby('date')[['net','control','etf']].mean().reset_index();D['episode']=(D.date.diff().dt.days.fillna(999)>7).cumsum();E=D.groupby('episode')[['net','control','etf']].mean();a=E.net-E.control
    X.append(dict(scope=scope,h=h,category=cat,period=period,state_reaction=f,events=len(S),dates=len(D),episodes=len(E),net=E.net.mean(),alpha=a.mean(),etf_alpha=(E.net-E.etf).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,net_trim3=np.sort(E.net)[:-3].mean() if len(a)>3 else np.nan))
S=pd.DataFrame(X);S.to_csv(O/'episode_summary.csv',index=False);print(S.query("h==12 and category in ['material_beat','material_miss'] and state_reaction in ['all','bear','bull']").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print((O/'result.json').read_text())
