from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_original_pool_exclusion_full_reset_sensitivity_20270102';O.mkdir(exist_ok=True)
V=pd.read_csv(R/'dot_original_pool_historical_provenance_20270102/excluded_rank_screen.csv',dtype={'excluded_code':str})
Q=pd.read_csv(R/'dot_original_pool_exclusion_2020_source_20270102/summary.csv',dtype={'code':str});Q=Q.rename(columns={'code':'excluded_code'})
A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();j=D.index('2020-03-16');k=C.index('sh.600745');assert A['trade'][j,k]==0 and A['volume'][j,k]==0
proof=dict(date='2020-03-16',symbol='sh.600745',official_trade=int(A['trade'][j,k]),official_volume=float(A['volume'][j,k]),daily_low=float(A['low'][j,k]),daily_high=float(A['high'][j,k]),reason='no actual trading that date, impossible eligible 10am positive-volume quote; not zero strategy return')
(O/'nontrade_proof.json').write_text(json.dumps(proof,indent=2))
V=V.merge(Q[['date','mode','excluded_code','signal_verified','signal_eligible']],on=['date','mode','excluded_code'],how='left',validate='one_to_one')
V['resolved_2020']=V.signal_verified.eq(True)|((V.date=='2020-03-16')&(V.excluded_code=='600745'))
V['changed']=V.possible_rank_disruption|V.signal_eligible.eq(True);V['unknown']=V.above_fifth_proxy&~V.quote_known&~V.resolved_2020
G=V.groupby(['date','mode']).agg(changed=('changed','any'),unknown=('unknown','any'),monotone=('original_order_monotone','all')).reset_index()
B=[]
for n,co in [('dot_2020_original_true_5m_pulse_calibration_20270102','2020'),('dot_native_old_true_5m_calibration_20270102','old41'),('dot_native_late_true_5m_rounds_20270102','late4')]:
 t=pd.read_csv(R/n/'summary.csv');t['cohort']=co;B.append(t)
B=pd.concat(B);assert len(B)==244
X=pd.concat([pd.read_csv(R/n/'results.csv').query("arm=='restored'") for n in ['dot_original_pool_exclusion_issuer_completion_20270102','dot_original_pool_exclusion_2020_counterfactual_20270102']]);assert len(X)==52 and X.settled.all()
P=B.merge(G,on=['date','mode'],validate='many_to_one');assert not P.unknown.any();assert P.changed.sum()==52
P=P.merge(X[['date','mode','capital','scenario','ret','marked_dd']].rename(columns={'ret':'restored_ret','marked_dd':'restored_dd'}),on=['date','mode','capital','scenario'],how='left',validate='one_to_one');assert P[P.changed].restored_ret.notna().all()
P['candidate_ret']=np.where(P.changed,P.restored_ret,P.ret);P['candidate_dd']=np.where(P.changed,P.restored_dd,P.marked_dd);P['delta']=P.candidate_ret-P.ret;P['dd_delta']=P.candidate_dd-P.marked_dd
P.to_csv(O/'calendar_pairs.csv',index=False);V.to_csv(O/'source_decisions.csv',index=False)
out=[];di={d:j for j,d in enumerate(D)}
for k,W in P.groupby(['capital','scenario']):
 for label,G in [('all61_proxy',W),('all60_monotone',W[W.monotone]),('old41',W[W.cohort=='old41']),('2020_extra',W[W.cohort=='2020']),('late4',W[W.cohort=='late4'])]:
  for mode,T in [('all',G)]+[(m,G[G['mode']==m]) for m in G['mode'].unique()]:
   d=T.delta.to_numpy();N=pd.DataFrame(dict(b=T.date.map(di)//60,d=d)).groupby('b').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);u=N[rng.integers(0,len(N),(10000,len(N)))].sum(1);u=u[:,0]/u[:,1]
   out.append(dict(capital=k[0],scenario=k[1],scope=label,mode=mode,dates=len(T),changed=int(T.changed.sum()),base=T.ret.mean(),candidate=T.candidate_ret.mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,lo=np.quantile(u,.025),hi=np.quantile(u,.975),risk_delta=T.dd_delta.mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("capital==50000 and scenario=='joint'").round(6).to_string(index=False))
r=dict(original_dates=P.date.nunique(),changed_dates=P[P.changed].date.nunique(),unchanged_dates=P[~P.changed].date.nunique(),unknown_dates=P[P.unknown].date.nunique(),proxy_order_dates=P[~P.monotone].date.nunique(),paths=len(P),new_counterfactual_paths=len(X))
(O/'result.json').write_text(json.dumps(r,indent=2));print(r)
