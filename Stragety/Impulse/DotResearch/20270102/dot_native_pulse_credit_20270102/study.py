from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_pulse_credit_20270102';O.mkdir(exist_ok=True);S=R/'dot_exchange_margin_20270102'
src=json.loads((S/'source.json').read_text());raw=(S/'sse_summary_raw.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==src['sha256'];v=json.loads(raw)
q=pd.DataFrame(v.get('result') or v['pageHelp']['data']);q['date']=pd.to_datetime(q.opDate,format='%Y%m%d');q=q.set_index('date').sort_index();M=q.rzye.astype(float).shift(1);g20=M.pct_change(20,fill_method=None);l=g20.rolling(120,min_periods=100).quantile(.2).shift(1);u=g20.rolling(120,min_periods=100).quantile(.8).shift(1)
credit=pd.DataFrame(dict(g20=g20,low=l,high=u,extreme=np.where(g20<=l,'low',np.where(g20>=u,'high','mid'))),index=q.index)
p=R/'v319/paths.csv';P=pd.read_csv(p);assert len(P)==656 and P.groupby(['cash','scenario']).size().eq(41).all()
P['date']=pd.to_datetime(P.start.astype(str),format='%Y%m%d');P=P.merge(credit.reset_index(),on='date',validate='many_to_one');assert len(P)==656 and P.g20.notna().all()
for k in ['net','gross','ten','to_request','to_fill','range_cost','commission','stamp','extra']:P[k+'_ret']=P[k]/P.cash
P['risk']=((P['mode']=='dip')&(P.extreme=='low'))|((P['mode']=='jump')&(P.extreme=='high'))
P['period']=np.where(P.date<pd.Timestamp('2024-01-01'),'early','recent')
rows=[];state=[]
for keys,V in P.groupby(['cash','scenario','mode']):
 for period,W in [('all',V),('early',V[V.period=='early']),('recent',V[V.period=='recent'])]:
  for name,a in [('original',np.ones(len(W))),('skip_risk',np.where(W.risk,0,1)),('half_risk',np.where(W.risk,.5,1))]:
   r=W.net_ret.to_numpy()*a;delta=r-W.net_ret.to_numpy()
   rows.append(dict(zip(['cash','scenario','mode'],keys),period=period,policy=name,dates=len(W),exposure=a.mean(),net=r.mean(),delta=delta.mean(),trim3=np.sort(r)[:-3].mean() if len(r)>3 else np.nan,delta_omit_best3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,wins=(r>0).mean(),risk_events=int(W.risk.sum())))
  for state0,Z in W.groupby('extreme'):
   r=Z.net_ret.to_numpy();state.append(dict(zip(['cash','scenario','mode'],keys),period=period,extreme=state0,dates=len(Z),net=r.mean(),median=np.median(r),trim3=np.sort(r)[:-3].mean() if len(r)>3 else np.nan,positive=int((r>0).sum()),gross=Z.gross_ret.mean(),ten=Z.ten_ret.mean(),to_request=Z.to_request_ret.mean()))
pd.DataFrame(rows).to_csv(O/'policy_summary.csv',index=False);pd.DataFrame(state).to_csv(O/'state_summary.csv',index=False)
P[['date','mode','cash','scenario','extreme','g20','risk','net_ret','gross_ret','ten_ret','to_request_ret']].to_csv(O/'event_paths.csv',index=False)
p2=R/'dot_pulse_systemic_minute_20270102'/'rounds.csv';Q=pd.read_csv(p2);Q=Q[(Q.variant=='base')&Q.settled&Q.scope.isin(['core','external'])].copy();Q['date']=pd.to_datetime(Q.start);Q=Q.merge(credit.reset_index(),on='date',validate='many_to_one');Q['period']=np.where(Q.date<pd.Timestamp('2024-01-01'),'early','recent')
t=Q.groupby(['group','pressure','extreme','period']).ret.agg(['size','mean']).reset_index();t.to_csv(O/'crossgroup.csv',index=False)
z=pd.DataFrame(rows);print(z.query("cash==50000 and scenario in ['base','joint']")[['scenario','mode','period','policy','dates','risk_events','exposure','net','delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(pd.DataFrame(state).query("cash==50000 and scenario=='base' and period=='all'").to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=P.date.nunique(),native_sha=hashlib.sha256(p.read_bytes()).hexdigest(),crossgroup_paths=len(Q),crossgroup_input_sha=hashlib.sha256(p2.read_bytes()).hexdigest(),source_sha=src['sha256']),indent=2))
