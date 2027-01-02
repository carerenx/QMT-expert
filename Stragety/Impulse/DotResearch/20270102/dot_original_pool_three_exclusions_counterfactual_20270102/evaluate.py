from pathlib import Path
import pandas as pd,numpy as np,json
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_original_pool_three_exclusions_counterfactual_20270102')
D=pd.read_csv(O/'paired.csv');P=D[D.settled_new&D.settled_base&D.all_held_5m_marked_new&D.all_held_5m_marked_base]
out=[]
for k,W in P.groupby(['capital','scenario']):
 for mode,V in [('all',W)]+[(x,W[W['mode']==x]) for x in W['mode'].unique()]:
  d=V.delta.to_numpy();out.append(dict(capital=k[0],scenario=k[1],mode=mode,dates=len(d),candidate=V.ret_new.mean(),base=V.ret_base.mean(),delta=d.mean(),risk_delta=V.risk_delta.mean(),positive=int((d>0).sum()),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.round(6).to_string(index=False));print(pd.read_csv(O/'issues.csv').to_string(index=False));L=pd.read_csv(O/'ledger_checks.csv');print('ledger max',L.max_error.max())
