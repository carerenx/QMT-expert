from pathlib import Path
import pandas as pd,numpy as np,json
R=Path.cwd();O=R/'research/dot_dynamic_constituent_affordability_fallback_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
L=pd.read_csv(R/'research/dot_dynamic_constituent_lot_feasibility_20270102/event_thresholds.csv').query("policy=='base' and strict_fresh and selected_pool");assert len(L)==48 and L.date.nunique()==48
B=[]
for name,n in [('dot_2020_original_true_5m_pulse_calibration_20270102','summary.csv'),('dot_native_old_true_5m_calibration_20270102','paired_rounds.csv'),('dot_native_late_true_5m_rounds_20270102','summary.csv')]:
 B.append(pd.read_csv(D/name/n))
B=pd.concat(B);assert B.settled.all() and not B.duplicated(['date','mode','capital','scenario']).any()
U=pd.read_csv(R/'research/dot_dynamic_constituent_strict_source_union_20270102/union_paths.csv').query("quality=='strict_union' and policy=='base'").copy();U['source_class']='strict_source_union'
V=pd.read_csv(R/'research/dot_dynamic_constituent_late_eligibility_execution_20270102/rounds.csv').query("policy=='base' and capital in [30000,50000]").copy();V['source_class']='alternate_source_eligibility_consensus';V['source']='THS'
Q=pd.concat([U,V],ignore_index=True);K=['date','group','capital','scenario','mode'];assert not Q.duplicated(K).any()
out=[]
for cap in [30000,50000]:
 for sc in ['normal','joint']:
  W=L.merge(B.query("capital==@cap and scenario==@sc")[['date','mode','capital','scenario','ret','marked_dd','firstseats']],on=['date','mode'],validate='one_to_one').rename(columns={'ret':'original_ret','marked_dd':'original_dd','firstseats':'original_firstseats'})
  W=W.merge(Q[K+['ret','marked_dd','firstseats','source_class','source']].rename(columns={'ret':'candidate_ret','marked_dd':'candidate_dd','firstseats':'candidate_firstseats'}),on=K,how='left',validate='one_to_one')
  W['native_pred']=W[f'native_seats_{cap}'];W['candidate_pred']=W[f'seats_{cap}']
  for rule,cond in [('zero_only',(W.native_pred==0)&(W.candidate_pred>=1)),('two_additional',(W.native_pred<=2)&(W.candidate_pred>=W.native_pred+2))]:
   X=W.copy();X['rule']=rule;X['trigger']=cond;X['verified_switch']=cond&X.candidate_ret.notna();X['unknown_switch']=cond&X.candidate_ret.isna();X['fallback_ret']=np.where(X.trigger,X.candidate_ret,X.original_ret);X['delta']=X.fallback_ret-X.original_ret;X['risk_delta']=np.where(X.trigger,X.candidate_dd-X.original_dd,0.);out.append(X)
V=pd.concat(out);V.to_csv(O/'all_calendar_paths.csv',index=False);P=V[V.trigger].copy();P.to_csv(O/'triggered_pairs.csv',index=False)
rows=[]
for key,W in V.groupby(['capital','scenario','rule']):
 elig=W[W.trigger];v=elig[elig.verified_switch];d=v.delta.to_numpy()
 rows.append(dict(capital=key[0],scenario=key[1],rule=key[2],calendar_dates=len(W),triggered=len(elig),verified=int(elig.verified_switch.sum()),unknown=int(elig.unknown_switch.sum()),strict_verified=int((v.source_class=='strict_source_union').sum()),alternate_verified=int((v.source_class=='alternate_source_eligibility_consensus').sum()),original_on_verified=v.original_ret.mean(),fallback_on_verified=v.fallback_ret.mean(),delta_on_verified=d.mean() if len(d) else np.nan,trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,risk_delta=v.risk_delta.mean(),all_calendar_adjustment=d.sum()/len(W) if not elig.unknown_switch.any() else np.nan))
A=pd.DataFrame(rows);A.to_csv(O/'summary.csv',index=False);print(A.round(5).to_string(index=False));print(P.query("scenario=='joint'")[['date','group','capital','rule','native_pred','candidate_pred','original_firstseats','candidate_firstseats','original_ret','candidate_ret','delta','source_class']].round(6).to_string(index=False));(O/'result.json').write_text(json.dumps(dict(fresh_dates=48,primary_3w_triggers=int(A.query("capital==30000 and scenario=='joint' and rule=='zero_only'").triggered.iloc[0]),primary_5w_triggers=int(A.query("capital==50000 and scenario=='joint' and rule=='zero_only'").triggered.iloc[0])),indent=2))
