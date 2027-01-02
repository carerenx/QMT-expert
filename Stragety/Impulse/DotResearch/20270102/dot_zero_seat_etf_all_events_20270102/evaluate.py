from pathlib import Path
import pandas as pd,numpy as np,json,shutil
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_seat_etf_all_events_20270102';D=Path(r'C:\01MyProject\QMT-expert-dot-research-20270101\Stragety\Impulse\DotResearch\20270102')
N=pd.read_csv(O/'original2026nov19/summary.csv');A=pd.read_csv(R/'dot_native_late_true_5m_rounds_20270102/summary.csv');K=['date','mode','capital','scenario'];Z=N[N.capital!=20000].merge(A,on=K,suffixes=('_new','_old'),validate='one_to_one');assert len(Z)==4 and (Z.ret_new-Z.ret_old).abs().max()==0 and (Z.marked_dd_new-Z.marked_dd_old).abs().max()==0
for f in (O/'original2026nov19').glob('*.csv'):shutil.copyfile(f,O/('nov19_'+f.name))
Q=pd.read_csv(D/'dot_dynamic_constituent_lot_feasibility_20270102/event_thresholds.csv').query("policy=='base' and selected_pool");assert len(Q)==61
P=pd.read_csv(R/'dot_zero_seat_etf_fallback_20270102/paired_fallback.csv');E=pd.read_csv(R/'dot_zero_seat_etf_fallback_20270102/reset_rounds.csv')
# Add Nov19 2w original zero with actual new execution; ETFs already existed in fixed 180 paths.
X=N[N.capital==20000].copy();X=X[['date','mode','capital','scenario','ret','marked_dd']].rename(columns={'ret':'original_ret','marked_dd':'original_dd'});X['group']='zz500';X['state_arm']='500';X['source_quality']='dynamic_zero_original_and_state'
X=X.merge(E[E.arm.astype(str)=='300'][K+['ret','marked_dd']].rename(columns={'ret':'signal_etf_ret','marked_dd':'signal_etf_dd'}),on=K,validate='one_to_one')
X=X.merge(E[E.arm.astype(str)=='500'][K+['ret','marked_dd']].rename(columns={'ret':'state_etf_ret','marked_dd':'state_etf_dd'}),on=K,validate='one_to_one')
X['cash_ret']=0.;X['cash_dd']=0.;X['dynamic_ret']=0.;X['dynamic_dd']=0.
P=pd.concat([P,X],ignore_index=True)
for cap in [20000,30000,50000]:
 dates=set(Q[Q[f'native_seats_{cap}']==0].date);assert dates==set(P[P.capital==cap].date)
for arm in ['signal_etf','state_etf','cash','dynamic']:
 P[arm+'_delta']=P[arm+'_ret']-P.original_ret;P[arm+'_dd_delta']=P[arm+'_dd']-P.original_dd
P.to_csv(O/'all_triggered_pairs.csv',index=False)
out=[]
for key,W in P.groupby(['capital','scenario']):
 for arm in ['signal_etf','state_etf','cash','dynamic']:
  d=W[arm+'_delta'].to_numpy()
  out.append(dict(capital=key[0],scenario=key[1],arm=arm,full_dates=61,triggers=len(W),mean_ret=W[arm+'_ret'].mean(),base=W.original_ret.mean(),mean_delta=d.mean(),risk_delta=W[arm+'_dd_delta'].mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,positive=int((d>0).sum()),all_calendar_mean_delta=d.sum()/61))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S[S.scenario=='joint'].round(6).to_string(index=False));print(P[(P.date=='2026-11-19')&(P.capital==20000)&(P.scenario=='joint')][['original_ret','signal_etf_ret','state_etf_ret','signal_etf_dd','state_etf_dd']].to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(original_dates=len(Q),triggers_2w=6,triggers_3w=2,triggers_5w=0,extra_replayed_paths=len(N),extra_old_reconciled=len(Z),extra_old_max_error=float((Z.ret_new-Z.ret_old).abs().max())),indent=2))
