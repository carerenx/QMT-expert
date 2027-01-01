from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_corporate_liquidity_transition_20270102';O.mkdir(exist_ok=True);B=R/'dot_corporate_liquidity_regime_20270102'
F=pd.read_csv(B/'states.csv');F['month']=pd.to_datetime(F.date).dt.to_period('M');F['prev_month']=F.month-12
q=F[['group','month','cash_breadth']].rename(columns={'month':'prev_month','cash_breadth':'prior_year_breadth'});F=F.merge(q,on=['group','prev_month'],how='left',validate='one_to_one');F['change']=F.cash_breadth-F.prior_year_breadth
F['transition']=np.where(F.change.isna(),'unknown',np.where(F.change<=-.1,'deterioration',np.where(F.change>=.1,'recovery','stable')))
F.to_csv(O/'states.csv',index=False)
P=pd.read_csv(B/'paths.csv').merge(F[['date','group','transition','change']],on=['date','group'],validate='many_to_one');P=P[P.transition!='unknown'];M=P.pivot(index=['h','clock','date','group','equity','corporate','transition'],columns='policy',values='net').reset_index();M=M.merge(P.groupby(['h','clock','date','group','equity','corporate','transition']).etf.first().reset_index(),validate='one_to_one')
masks={'absolute_pressure':M.corporate=='pressure','yoy_deterioration':M.transition=='deterioration','yoy_recovery':M.transition=='recovery'};Y=[];D0=[];clusters=[]
for (h,c),X in M.groupby(['h','clock']):
 for name,mask0 in masks.items():
  m=mask0.loc[X.index];W=X.copy();W['active']=m;W['conditional']=np.where(m,X.buffer if name!='yoy_recovery' else X.release,0);W['control']=np.where(m,X.lowvol,0);W['etf_same']=np.where(m,X.etf,0);W['base']=X.lowvol.where(X.equity!='bear',0)
  for per,V in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
   if V.empty:continue
   Q=V.groupby('date')[['active','conditional','control','etf_same','base']].mean();d=Q.conditional-Q.control;act=Q[Q.active>0];a=act.conditional-act.control
   Y.append(dict(h=h,clock=c,period=per,policy=name,dates=len(Q),active_dates=len(act),net=Q.conditional.mean(),same_risk_delta=d.mean(),same_risk_trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,active_delta=a.mean(),active_trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,net_trim3=np.sort(Q.conditional)[:-3].mean() if len(Q)>3 else np.nan,base=Q.base.mean()))
  A=W.groupby('date')[['active','conditional','control','etf_same']].mean();A=A[A.active>0].reset_index();A['month']=pd.to_datetime(A.date).dt.to_period('M').astype(int);gap=2 if h==40 else 1;A['cluster']=(A.month.diff().fillna(100)>gap).cumsum()
  for k,Z in A.groupby('cluster'):
   clusters.append(dict(h=h,clock=c,policy=name,cluster=int(k),start=Z.date.iloc[0],end=Z.date.iloc[-1],dates=len(Z),net=Z.conditional.mean(),delta=(Z.conditional-Z.control).mean(),etf_delta=(Z.conditional-Z.etf_same).mean()))
S=pd.DataFrame(Y);S.to_csv(O/'summary.csv',index=False);C=pd.DataFrame(clusters);C.to_csv(O/'clusters.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(F),usable=int((F.transition!='unknown').sum()),clusters=len(C),state_count=F.transition.value_counts().to_dict(),method='fixed +/-10pp prior-year comparison, clustering contiguous months, all group selections unchanged'),indent=2));print(S.query("period=='all'").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(C.to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

