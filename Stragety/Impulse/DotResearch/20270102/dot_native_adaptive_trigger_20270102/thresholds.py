from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_adaptive_trigger_20270102';O.mkdir(exist_ok=True);S=R/'dot_option_risk_forecast_20270102/features_daily_local.csv'
D=pd.read_csv(S,parse_dates=['date']).set_index('date').sort_index();assert D.index.is_unique and len(D)==1608
D['raw10']=D.ten/D.close.shift(10)-1;D['raw3']=D.ten/D.close.shift(3)-1;D['prior_sigma']=np.log(D.close).diff().rolling(20,min_periods=20).std().shift(1)
base=D.loc[:'2020-12-31',['raw10','raw3','prior_sigma']].dropna();a=float((base.raw10<-.04).mean());b=float((base.raw3>.025).mean());sigma=float(base.prior_sigma.median());assert .01<a<.4 and .01<b<.4 and .005<sigma<.03
D['quantile_dip']=np.minimum(-.02,D.raw10.rolling(252,min_periods=200).quantile(a).shift(1)).fillna(-.04);D['quantile_jump']=np.maximum(.0125,D.raw3.rolling(252,min_periods=200).quantile(1-b).shift(1)).fillna(.025);D['vol_dip']=(-.04*D.prior_sigma/sigma).where(D.prior_sigma.notna(),-.04).clip(upper=-.02);D['vol_jump']=(.025*D.prior_sigma/sigma).where(D.prior_sigma.notna(),.025).clip(lower=.0125)
# Raw fixed thresholds exactly reproduce the prior historical market clock's raw conditions.
S0=pd.read_csv(R/'dot_regime_20270101/states.csv',parse_dates=['day']).set_index('day');J=D.join(S0,how='inner');assert ((J.raw10<-.04)==J.raw_dip).all() and ((J.raw3>.025)==J.raw_jump).all()
D[['raw10','raw3','prior_sigma','quantile_dip','quantile_jump','vol_dip','vol_jump']].to_csv(O/'thresholds.csv')
P=[]
for y,W in D[D.index.year>=2021].groupby(D[D.index.year>=2021].index.year):
 for k,di,ju in [('fixed',-.04,.025),('quantile',W.quantile_dip,W.quantile_jump),('vol',W.vol_dip,W.vol_jump)]:
  P.append(dict(year=y,model=k,days=len(W),raw_dip=int((W.raw10<di).sum()),raw_jump=int((W.raw3>ju).sum()),mean_dip=float(np.mean(di)),mean_jump=float(np.mean(ju))))
pd.DataFrame(P).to_csv(O/'threshold_aggregate.csv',index=False);(O/'protocol.json').write_text(json.dumps(dict(rule='frequency-calibrated quantile thresholds fixed 2020 observed raw pulse frequency, prior252 actual raw moves only, min200; magnitude floor half original. Volatility-scale alternative 2020 sigma median, prior 20d daily close vol, same floor. No strategy returns used to calibrate.',training_dip_frequency=a,training_jump_frequency=b,training_sigma=sigma,raw_original_dates_matched=len(J),source_sha=hashlib.sha256(S.read_bytes()).hexdigest(),note='2026 Aug21-Oct19 actual minute gap is not filled; old continuous exact training/execution through Aug6 only.'),indent=2));print(pd.DataFrame(P).round(5).to_string(index=False),flush=True)

