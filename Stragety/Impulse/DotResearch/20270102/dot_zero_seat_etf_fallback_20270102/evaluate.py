from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_seat_etf_fallback_20270102';D=Path(r'C:\01MyProject\QMT-expert-dot-research-20270101\Stragety\Impulse\DotResearch\20270102')
E=pd.read_csv(O/'reset_rounds.csv');A=pd.read_csv(R/'dot_native_pulse_integer_etf_control_20270102/reset_rounds.csv');K=['date','mode','capital','arm','scenario'];Z=E[E.capital!=20000].merge(A,on=K,suffixes=('_new','_old'),validate='one_to_one');assert len(Z)==120 and (Z.ret_new-Z.ret_old).abs().max()==0 and (Z.marked_dd_new-Z.marked_dd_old).abs().max()==0
print('120 existing ETF paths exactly match')
B=pd.read_csv(R/'dot_dynamic_constituent_2w_affordability_fallback_20270102/paired_2w.csv')[['date','group','capital','scenario','mode','ret','marked_dd','original_ret','original_dd','source_quality']].rename(columns={'ret':'dynamic_ret','marked_dd':'dynamic_dd'})
C=pd.read_csv(D/'dot_dynamic_constituent_affordability_fallback_20270102/triggered_pairs.csv').query("capital==30000 and rule=='zero_only'")[['date','group','capital','scenario','mode','candidate_ret','candidate_dd','original_ret','original_dd','source_class']].rename(columns={'candidate_ret':'dynamic_ret','candidate_dd':'dynamic_dd','source_class':'source_quality'})
P=pd.concat([B,C],ignore_index=True);assert len(P)==14;P['state_arm']=P.group.map({'hs300':'300','zz500':'500'})
E1=E[E.arm.astype(str)=='300'][['date','mode','capital','scenario','ret','marked_dd','firstseats']].rename(columns={'ret':'signal_etf_ret','marked_dd':'signal_etf_dd','firstseats':'signal_etf_seats'})
P=P.merge(E1,on=['date','mode','capital','scenario'],validate='one_to_one')
E2=E.copy();E2['state_arm']=E2.arm.astype(str);P=P.merge(E2[['date','mode','capital','scenario','state_arm','ret','marked_dd','firstseats']].rename(columns={'ret':'state_etf_ret','marked_dd':'state_etf_dd','firstseats':'state_etf_seats'}),on=['date','mode','capital','scenario','state_arm'],validate='one_to_one');P['cash_ret']=0.;P['cash_dd']=0.
for k in ['signal_etf','state_etf','dynamic','cash']:
 P[k+'_delta']=P[k+'_ret']-P.original_ret;P[k+'_dd_delta']=P[k+'_dd']-P.original_dd
P.to_csv(O/'paired_fallback.csv',index=False)
print(P[P.scenario=='joint'][['date','capital','original_ret','dynamic_ret','signal_etf_ret','state_etf_ret','original_dd','dynamic_dd','signal_etf_dd','state_etf_dd']].round(6).to_string(index=False))
out=[]
for key,W in P.groupby(['capital','scenario']):
 for label,Q in [('all',W),('strict_dynamic_only',W[W.source_quality.isin(['local_strict','hf_strict','strict_source_union'])])]:
  if Q.empty:continue
  for k in ['signal_etf','state_etf','dynamic','cash']:
   d=Q[k+'_delta'].to_numpy();out.append(dict(capital=key[0],scenario=key[1],scope=label,policy=k,dates=len(Q),ret=Q[k+'_ret'].mean(),reference=Q.original_ret.mean(),delta=d.mean(),risk_delta=Q[k+'_dd_delta'].mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,positive=int((d>0).sum())))
S=pd.DataFrame(out);S.to_csv(O/'fallback_summary.csv',index=False);print(S.query("scenario=='joint'").round(5).to_string(index=False))
L=pd.read_csv(O/'ledger_checks.csv');r=dict(paths=len(E),settled=int(E.settled.sum()),orders=int(E.fills.sum()),max_ledger_error=float(L.ledger_error.max()),old_paths=len(Z),old_return_error=float((Z.ret_new-Z.ret_old).abs().max()),old_dd_error=float((Z.marked_dd_new-Z.marked_dd_old).abs().max()),triggered_pairs=len(P))
(O/'result.json').write_text(json.dumps(r,indent=2));print(r)
