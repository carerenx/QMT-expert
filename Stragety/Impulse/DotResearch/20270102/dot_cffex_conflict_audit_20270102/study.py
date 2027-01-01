from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,io
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_conflict_audit_20270102';O.mkdir(exist_ok=True);S=R/'dot_cffex_market_features_20270102';T=R/'dot_cffex_skew_term_20270102';U=R/'dot_cffex_daily_market_20270102'
A=pd.read_csv(S/'full_audit.csv');bad=A.loc[A.close_ohl_conflict>0,'date'].tolist();assert bad==['2020-03-31','2022-12-20'];rows=[]
for dd in bad:
 p=U/'raw'/(dd.replace('-','')+'.csv');Q=pd.read_csv(io.StringIO(p.read_bytes().decode('gb18030')),dtype=str);Q.columns=['contract','open','high','low','volume','amount','oi','oi_change','close','settle','pre_settle','chg1','chg2','delta'];Q.contract=Q.contract.str.strip()
 for c in Q.columns[1:]:Q[c]=pd.to_numeric(Q[c],errors='coerce')
 live=Q[Q.contract.str.match(r'^((IF|IH|IC|IM)\d{4}|(IO|HO|MO)\d{4}-[CP]-\d+)$',na=False)&(Q.volume>0)];badrow=live[~((live.close>=live.low-.0001)&(live.close<=live.high+.0001)&(live.high>=live.low))].copy();badrow['date']=dd;rows.append(badrow)
B=pd.concat(rows);assert len(B)==14;B.to_csv(O/'actual_conflicts_local.csv',index=False);C=B.assign(product=B.contract.str[:2],close_below=B.close<B.low,close_above=B.close>B.high).groupby(['date','product']).agg(count=('contract','size'),close_below=('close_below','sum'),close_above=('close_above','sum'),min_volume=('volume','min'),max_volume=('volume','max')).reset_index();C.to_csv(O/'conflict_aggregate.csv',index=False)
# Conservative quarantine of entire 2 dates, without repairing genuine exchange quotes.
for f,name in [(S,'features'),(T,'skew')]:
 Q=pd.read_csv(f/'full_features.csv');assert Q.date.is_unique and len(Q)==1697;Q.loc[Q.date.isin(bad),Q.columns!='date']=np.nan;Q.to_csv(O/(name+'_quarantined.csv'),index=False)
# Re-run frozen annual risk forecast, replacing only verified input paths. No in-place changes.
src=R/'dot_derivatives_realized_risk_forecast_20270102/study.py';s=src.read_text(encoding='utf8');s=s.replace("O=R/'dot_derivatives_realized_risk_forecast_20270102'","O=R/'dot_cffex_conflict_audit_20270102'").replace("A/'full_features.csv'","O/'features_quarantined.csv'").replace("B/'full_features.csv'","O/'skew_quarantined.csv'")
(O/'forecast_retest.py').write_text(s,encoding='utf8');ns={};exec(compile(s,'quarantined_frozen_forecast','exec'),ns)
x=pd.read_csv(R/'dot_derivatives_realized_risk_forecast_20270102/overall.csv').set_index('model');y=pd.read_csv(O/'overall.csv').set_index('model');Z=x[['n','qlike','log_mse']].join(y[['n','qlike','log_mse']],lsuffix='_before',rsuffix='_quarantined');Z['qlike_diff']=Z.qlike_quarantined-Z.qlike_before;Z.to_csv(O/'forecast_comparison.csv')
summary=dict(conflicts=len(B),dates=bad,source_sha=hashlib.sha256((U/'source_manifest.json').read_bytes()).hexdigest(),method='both full dates quarantine all features; rerun annual frozen forecast only; no source modification',forecast_n_before=int(x.n.iloc[0]),forecast_n_after=int(y.n.iloc[0]),max_abs_qlike_diff=float(abs(Z.qlike_diff).max()));(O/'conflict_result.json').write_text(json.dumps(summary,indent=2));print(C.to_string(index=False));print(Z.round(5).to_string(),flush=True)

