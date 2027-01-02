from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_state_post_provenance_stability_20270102';O.mkdir(exist_ok=True);P=R/'dot_original_pool_exclusion_full_reset_sensitivity_20270102';D=pd.read_csv(P/'calendar_pairs.csv');cal=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz')['dates'].tolist();di={d:j for j,d in enumerate(cal)}
protocol=dict(scope='Evaluate absolute state returns after explicit three-exclusion counterfactual on complete61 true5m reset dates, strict monotone60 sensitivity. Fixed periods >=2020, 2022/23, >=2024, late4, normal/joint and both capitals; calendar 60-trading-day block bootstrap means, trim largest three distinct dates, no new thresholds, no assumption of independent state arms. Original and restored fixed candidate both descriptive not live recommendations.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
out=[]
for cap in [30000,50000]:
 for sc in ['normal','joint']:
  for label,V in [('all61_proxy',D),('all60_monotone',D[D.monotone])]:
   W=V[(V.capital==cap)&(V.scenario==sc)]
   for period,S in [('all',W),('2020',W[W.date<'2021-01-01']),('2022_23',W[(W.date>='2022-01-01')&(W.date<'2024-01-01')]),('2024plus',W[W.date>='2024-01-01']),('late4',W[W.date>'2026-08-06'])]:
    for mode,T in S.groupby('mode'):
     for name,ret,dd in [('original','ret','marked_dd'),('restored','candidate_ret','candidate_dd')]:
      v=T[ret].to_numpy();n=len(v);a=pd.DataFrame(dict(b=T.date.map(di)//60,v=v)).groupby('b').v.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);x=a[rng.integers(0,len(a),(10000,len(a)))].sum(1);x=x[:,0]/x[:,1]
      out.append(dict(capital=cap,scenario=sc,quality=label,period=period,mode=mode,arm=name,dates=n,mean=v.mean(),median=np.median(v),win_rate=(v>0).mean(),trim3=np.sort(v)[:-3].mean() if n>3 else np.nan,block_lo=np.quantile(x,.025),block_hi=np.quantile(x,.975),blocks=len(a),risk_mean=T[dd].mean(),risk_worst=T[dd].min()))
S=pd.DataFrame(out);S.to_csv(O/'state_stability.csv',index=False)
print(S.query("capital==50000 and scenario=='joint' and quality=='all60_monotone'").round(5).to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(original_dates=D.date.nunique(),strict_monotone_dates=D[D.monotone].date.nunique(),patterns=len(S),note='No strategy parameter or data was modified.'),indent=2))
