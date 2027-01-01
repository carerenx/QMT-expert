from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_quarterly_value_staggered_20270102';P=pd.read_csv(O/'curves.csv')
rows=[];curves=[]
for (g,capital,slip,part,pol),Q in P.groupby(['group','capital','slip','participation','policy']):
 x=Q.pivot(index='date',columns='clock',values='nav').sort_index();assert list(x.columns)==[0,20] and x.notna().all().all()
 nav=x.sum(axis=1);cash=Q.groupby('date').cash.sum().reindex(x.index);assert len(nav)==1355
 ret=nav.pct_change();ret.iloc[0]=nav.iloc[0]/(2*capital)-1
 curves.append(pd.DataFrame(dict(date=x.index,nav=nav,cash=cash,group=g,capital=2*capital,slip=slip,participation=2*part,policy=pol)))
 for per,mask in [('early',x.index<'2024-01-01'),('recent',x.index>='2024-01-01'),('all',np.ones(len(x),bool))]:
  v=ret.loc[mask];eq=np.r_[1,np.cumprod(1+v)];rows.append(dict(group=g,capital=2*capital,slip=slip,participation=2*part,policy=pol,period=per,days=len(v),total=eq[-1]-1,annual=eq[-1]**(252/len(v))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),cash=(cash.loc[mask]/nav.loc[mask]).mean()))
S=pd.DataFrame(rows);S.to_csv(O/'stagger_summary.csv',index=False);pd.concat(curves).to_csv(O/'stagger_curves.csv',index=False);A=S.groupby(['capital','slip','participation','policy','period']).agg(annual=('annual','mean'),dd=('dd','mean'),worst=('annual','min'),cash=('cash','mean'),positive=('annual',lambda x:int((x>0).sum()))).reset_index()
Q=pd.concat([pd.read_csv(R/'dot_quarterly_value_small_stress_20270102'/'summary.csv'),pd.read_csv(R/'dot_quarterly_value_minute_20270102'/'summary.csv').query("h==40 and capital==100000 and policy in ['nonbear_value','nonbear_lowvol','nonbear_etf']")])
Q=Q.groupby(['group','capital','slip','participation','policy','period'])[['annual','dd']].mean().reset_index().rename(columns={'annual':'single_annual','dd':'single_dd'})
V=S.merge(Q,on=['group','capital','slip','participation','policy','period'],how='left',validate='one_to_one');V['delta']=V.annual-V.single_annual;V['dd_change']=V.dd-V.single_dd
B=V.groupby(['capital','slip','participation','policy','period']).agg(single_annual=('single_annual','mean'),single_dd=('single_dd','mean'),delta=('delta','mean'),dd_change=('dd_change','mean'),matched=('single_annual','count')).reset_index()
A=A.merge(B,on=['capital','slip','participation','policy','period'],validate='one_to_one')
A.to_csv(O/'stagger_aggregate.csv',index=False);V.to_csv(O/'paired_group_summary.csv',index=False)
print(A.query("policy=='nonbear_value'")[['capital','slip','participation','period','annual','dd','worst','single_annual','single_dd','delta','dd_change','matched']].to_string(index=False,float_format=lambda x:f'{x*100:.2f}'))
print("portfolios",len(S)//3)
