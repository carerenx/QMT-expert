from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_quarterly_value_small_stress_20270102';src=R/'dot_quarterly_value_minute_20270102'
D=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);start=D.searchsorted('2021-01-01')
P=pd.read_csv(src/'curves.csv');P=P[(P.h==40)&P.policy.isin(['nonbear_value','nonbear_etf','nonbear_lowvol'])]
rows=[];events=[]
for (capital,clock,participation),Z in P.groupby(['capital','clock','participation']):
 # Exactly allocated independent accounts; common chronological daily marks.
 x=Z.pivot(index='date',columns=['policy','group'],values='nav').sort_index();assert x.notna().all().all()
 ps=['nonbear_value','nonbear_etf','nonbear_lowvol'];gs=list(x[ps[0]].columns)
 assert len(gs)==7
 # For stress only, drop best full-period group for candidate and same group for controls.
 end=(x[ps[0]].iloc[-1]/capital-1);best=str(end.idxmax())
 for scope,G in [('all7',gs),('omit_best',[z for z in gs if z!=best])]:
  nav=pd.DataFrame({p:x[p][G].sum(axis=1)/(capital*len(G)) for p in ps})
  ret=nav.pct_change();ret.iloc[0]=nav.iloc[0]-1
  n=len(nav);idx=np.arange(n)
  # Plan decision at anchor+clock and entry the next date; cycles fixed 41 dates. Pre-entry cash stays.
  cycle=np.floor((idx-clock-1)/41).astype(int);cycle[cycle<0]=-1
  W=ret.copy();W['cycle']=cycle;W['date']=W.index
  er=W.groupby('cycle')[ps].agg(lambda a:float(np.prod(1+a)-1));er['cycle_start']=W.groupby('cycle').date.first()
  er=er[er.index>=0];er['delta']=er.nonbear_value-er.nonbear_etf
  for z in er.itertuples():events.append(dict(capital=capital,clock=clock,participation=participation,scope=scope,cycle=z.Index,cycle_start=z.cycle_start,value=z.nonbear_value,etf=z.nonbear_etf,lowvol=z.nonbear_lowvol,delta=z.delta))
  for per,mask in [('early',nav.index<'2024-01-01'),('recent',nav.index>='2024-01-01'),('all',np.ones(n,bool))]:
   w=ret.loc[mask];val=np.r_[1,np.cumprod(1+w.nonbear_value)];et=np.r_[1,np.cumprod(1+w.nonbear_etf)];lo=np.r_[1,np.cumprod(1+w.nonbear_lowvol)]
   rr=er if per=='all' else er[er.cycle_start<'2024-01-01'] if per=='early' else er[er.cycle_start>='2024-01-01']
   # Trim exactly the three largest event differentials; no changed trading simulation.
   trim=rr.sort_values('delta').iloc[:-3] if len(rr)>3 else rr.iloc[:0]
   def st(a):return a[-1]**(252/len(w))-1,(a/np.maximum.accumulate(a)-1).min()
   av,dv=st(val);ae,de=st(et);al,dl=st(lo)
   rows.append(dict(capital=capital,clock=clock,participation=participation,scope=scope,period=per,omitted_group=best if scope=='omit_best' else '',days=len(w),annual_value=av,annual_etf=ae,annual_lowvol=al,dd_value=dv,dd_etf=de,dd_lowvol=dl,cycles=len(rr),mean_delta=rr.delta.mean(),trim3_delta=trim.delta.mean(),cycle_win=(rr.delta>0).mean(),trim_value_compound=float(np.prod(1+trim.nonbear_value)-1) if len(trim) else np.nan,trim_etf_compound=float(np.prod(1+trim.nonbear_etf)-1) if len(trim) else np.nan))
S=pd.DataFrame(rows);S.to_csv(O/'sensitivity_summary.csv',index=False);pd.DataFrame(events).to_csv(O/'cycle_paths.csv',index=False)
print(S.query("period=='all'")[['capital','clock','participation','scope','annual_value','annual_etf','dd_value','mean_delta','trim3_delta','cycle_win']].to_string(index=False,float_format=lambda x:f'{100*x:.2f}'))
print(S.query("period=='recent'")[['capital','clock','participation','scope','annual_value','annual_etf','mean_delta','trim3_delta']].to_string(index=False,float_format=lambda x:f'{100*x:.2f}'))
