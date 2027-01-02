from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_original_pool_exclusion_issuer_completion_20270102'
A=pd.read_csv(O/'results.csv');B=pd.read_csv(R/'dot_original_pool_three_exclusions_counterfactual_20270102/results.csv');K=['date','mode','capital','scenario','arm'];Z=A.merge(B[B.settled],on=K,suffixes=('_new','_old'),validate='one_to_one');assert len(Z)==84 and (Z.ret_new-Z.ret_old).abs().max()==0 and (Z.marked_dd_new-Z.marked_dd_old).abs().max()==0
P=pd.read_csv(O/'paired.csv');assert P.settled_new.all() and P.settled_base.all();out=[]
for k,W in P.groupby(['capital','scenario']):
 for m,V in [('all',W)]+[(x,W[W['mode']==x]) for x in W['mode'].unique()]:
  d=V.delta.to_numpy();out.append(dict(capital=k[0],scenario=k[1],mode=m,dates=len(d),candidate=V.ret_new.mean(),base=V.ret_base.mean(),delta=d.mean(),risk_delta=V.risk_delta.mean(),positive=int((d>0).sum()),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.round(6).to_string(index=False));L=pd.read_csv(O/'ledger_checks.csv');r=dict(previous_settled=len(Z),same_paths=len(Z),max_ret_error=float((Z.ret_new-Z.ret_old).abs().max()),max_dd_error=float((Z.marked_dd_new-Z.marked_dd_old).abs().max()),new_settled=len(A)-len(Z),max_ledger_error=float(L.max_error.max()));print(r);(O/'reconciliation.json').write_text(json.dumps(r,indent=2))
