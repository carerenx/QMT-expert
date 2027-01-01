from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_hmm_native_pulse_state_20270102';O.mkdir(exist_ok=True)
S=R/'dot_filtered_market_regime_hmm_20270102';H=pd.read_csv(S/'filtered_daily.csv').set_index('date');A=pd.read_csv(R/'dot_cffex_spot_index_source_20270102/spot_daily.csv',dtype={'code':str});dates=A[A.code=='sh.000300'].date.tolist();prior=dict(zip(dates[1:],dates[:-1]))
P=pd.read_csv(R/'dot_cffex_pulse_state_20270102/event_aggregate.csv');P=P[['date','capital','group','mode','net','sample']];Q=pd.read_csv(R/'dot_ths_v312_late_round_20270102/v314_summary.csv',dtype={'start':str});Q=Q[Q.scenario=='base'];late=pd.DataFrame(dict(date=pd.to_datetime(Q.start,format='%Y%m%d').dt.strftime('%Y-%m-%d'),capital=Q.cash,group='native',mode='dip',net=Q.pct/100,sample='new_late'))
P=pd.concat([P,late],ignore_index=True);P['prior']=P.date.map(prior);P=P.merge(H[['state','confidence','p_high_vol','p_bull','p_bear','p_range']],left_on='prior',right_index=True,how='inner',validate='many_to_one')
# Fixed hypotheses: high volatility risk scale one-half; soft scale 1-0.5*probability(high_vol).
# For jump only prefer trend/range (no claim that high vol must be bearish); same exposure comparison.
P['half_highvol']=np.where(P.state=='high_vol',.5,1.);P['soft_highvol']=1-.5*P.p_high_vol;P['jump_nonstress']=np.where((P['mode']=='jump')&P.state.isin(['high_vol','bear']),0.,1.)
P.to_csv(O/'event_state_aggregate.csv',index=False);summary=[];states=[]
for (sample,cap,g,mode),X in P.groupby(['sample','capital','group','mode']):
 for per,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[X.date>='2024-01-01'])]:
  if Y.empty:continue
  W=Y.groupby('date').agg(net=('net','mean'),state=('state','first'),confidence=('confidence','first'),half_highvol=('half_highvol','first'),soft_highvol=('soft_highvol','first'),jump_nonstress=('jump_nonstress','first'))
  for state,Z in W.groupby('state'):states.append(dict(sample=sample,capital=cap,group=g,mode=mode,period=per,state=state,dates=len(Z),net=Z.net.mean(),trim3=np.sort(Z.net)[:-3].mean() if len(Z)>3 else np.nan,loss=(Z.net<0).mean()))
  for k in ['half_highvol','soft_highvol','jump_nonstress']:
   f=W[k];v=W.net;delta=v*(f-f.mean());summary.append(dict(sample=sample,capital=cap,group=g,mode=mode,period=per,policy=k,dates=len(W),mean_factor=f.mean(),base=v.mean(),net=(f*v).mean(),same_risk=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan))
C=pd.DataFrame(states);C.to_csv(O/'state_summary.csv',index=False);B=pd.DataFrame(summary);B.to_csv(O/'policy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),unique_dates=P.date.nunique(),state_model_sha=hashlib.sha256((S/'filtered_daily.csv').read_bytes()).hexdigest(),method='previous close filtered HMM state only, native and external actual-minute round outcome weight proxies (not new real orders); date clustered'),indent=2));print(C[(C.period=='all')&(C.capital==50000)].round(4).to_string(index=False));print(B[(B.period=='all')&(B.capital==50000)].round(4).to_string(index=False),flush=True)

