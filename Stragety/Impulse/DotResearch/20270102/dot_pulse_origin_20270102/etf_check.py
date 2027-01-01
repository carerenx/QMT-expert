from pathlib import Path
import json,pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_origin_20270102';SRC=R/'dot_etf_expansion_20270102'
s=(SRC/'study.py').read_text(encoding='utf8').split("rows=[];events=[];locks={}")[0];exec(compile(s,'checked_fund_reader','exec'),globals());O=R/'dot_pulse_origin_20270102';SRC=R/'dot_etf_expansion_20270102'
s0=float(json.loads((R/'dot_etf_risk_scale_20270102'/'result.json').read_text())['sigma0']);rows=[]
for c,F in fund.items():
 T=pq.ParquetFile(SRC/(c+'.parquet')).read(columns=['timestamp','close']).to_pandas();T=T[T.timestamp>='2020-01-01'];p=T.close.to_numpy().reshape(-1,241);assert len(p)==len(F)
 F=F.copy();F['open0']=F.ten*p[:,0]/p[:,30];F['gap']=np.log(F.open0/F.close.shift(1));F['am']=np.log(F.ten/F.open0);F['sigma']=np.log(F.close).diff().rolling(20).std().shift(1)
 locks={'dip':-1,'jump':-1}
 for j,(d,z) in enumerate(F.iterrows()):
  if d not in common or not np.isfinite(z.sigma):continue
  dip=z.r10<-.04*z.sigma/s0;jump=z.r3>.025*z.sigma/s0 and not dip
  if not(dip or jump) or not z.tradable:continue
  mode='dip' if dip else 'jump';h=12 if dip else 3
  if j<locks[mode]:continue
  locks[mode]=j+h+1;sg=-1 if dip else 1;total=sg*np.log1p(z.r10 if dip else z.r3);gap=sg*z.gap;am=sg*z.am
  origin=('overnight' if gap>=am else 'intraday') if gap+am>=.5*total else 'cumulative'
  r=z[f'forward{h}']-.002;etf=fund['510300'].loc[d,f'forward{h}']-.002
  rows.append(dict(code=c,date=str(d.date()),mode=mode,origin=origin,r=r,etf=etf,alpha=r-etf,frac=(gap+am)/total,cap=z[f'cap{h}']))
P=pd.DataFrame(rows);P.to_csv(O/'etf_origin_paths.csv',index=False);out=[]
for mode,W in P.groupby('mode'):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  for st,Z in V.groupby('origin'):
   Q=Z.groupby('date')[['r','alpha']].mean()
   out.append(dict(mode=mode,period=per,origin=st,n=len(Z),dates=len(Q),funds=Z.code.nunique(),net=Q.r.mean(),alpha=Q.alpha.mean(),trim3=np.sort(Q.r)[:-3].mean() if len(Q)>3 else np.nan,cap=Z.cap.mean()))
S=pd.DataFrame(out);S.to_csv(O/'etf_origin_summary.csv',index=False);print(S.to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
