from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_index_rotation_20270102';ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns)
F=pd.read_csv(O/'feature_audit.csv');D=pd.DatetimeIndex(pd.to_datetime(F.date));a=ns['F']['510300'];b=ns['F']['510500'];d=a.index.intersection(b.index);# align formal sample starting exact 2020
d=d[(d>=pd.Timestamp('2020-01-01'))&(d<=D.max())]; F.index=d.get_indexer(D);assert (F.index>=0).all() and all(str(d[j].date())==x.date for j,x in F.iterrows())
e=np.stack([a.reindex(d).adj_open,b.reindex(d).adj_open],axis=1);assert np.isfinite(e).all()
rows=[];s=[];anchor=d.searchsorted('2021-01-01')
for h in [5,20]:
 for clock in [0,h//2]:
  ds=range(anchor+clock,len(d)-1,h);signal={j+1:F.loc[j] for j in ds if j in F.index};begin=anchor+clock+1
  for cost in [.001,.002]:
   for pol in ['equal','large','small','etf_momentum','dynamic_breadth','static_breadth','dynamic_median','static_median','nonbear_equal','nonbear_dynamic_breadth','nonbear_static_breadth','nonbear_etf_momentum']:
    nav=1.;w=np.array([0.,0.]);turn=0.;trades=0
    for j in range(begin,len(d)-1):
     if j in signal:
      x=signal[j];p=pol.replace('nonbear_','');target={'equal':[.5,.5],'large':[1.,0.],'small':[0.,1.],'etf_momentum':[1.,0.] if x.etf_large>=x.etf_small else [0.,1.],'dynamic_breadth':[1.,0.] if x.brlarge>=x.brsmall else [0.,1.],'static_breadth':[1.,0.] if x.staticlarge>=x.staticsmall else [0.,1.],'dynamic_median':[1.,0.] if x.medlarge>=x.medsmall else [0.,1.],'static_median':[1.,0.] if x.staticmedlarge>=x.staticmedsmall else [0.,1.]}[p]
      target=np.array(target) if not(pol.startswith('nonbear_') and x.state=='bear') else np.zeros(2)
      t=abs(target-w).sum();nav*=1-cost*t;turn+=t;trades+=t>.001;w=target
     rr=e[j+1]/e[j];g=1-w.sum()+np.dot(w,rr);nav*=g;w=w*rr/g
     rows.append(dict(h=h,clock=clock,cost=cost,policy=pol,date=str(d[j+1].date()),nav=nav,turn=turn,trades=trades,cash=1-w.sum()))
P=pd.DataFrame(rows);P.to_csv(O/'continuous_curves.csv',index=False)
for (h,clock,cost,pol),W in P.groupby(['h','clock','cost','policy']):
 for per,Z in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  if Z.empty:continue
  start=W.loc[W.index<Z.index.min(),'nav'];v=Z.nav.to_numpy()/(start.iloc[-1] if len(start) else 1);v=np.r_[1,v];s.append(dict(h=h,clock=clock,cost=cost,policy=pol,period=per,days=len(Z),annual=v[-1]**(252/len(Z))-1,total=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min(),trades=int(Z.trades.iloc[-1]-(W.loc[W.index<Z.index.min(),'trades'].iloc[-1] if len(start) else 0)),cash_mean=Z.cash.mean()))
S=pd.DataFrame(s);S.to_csv(O/'continuous_summary.csv',index=False);print(S.query("period=='all' and cost==.001 and policy in ['equal','dynamic_breadth','static_breadth','dynamic_median','etf_momentum','nonbear_dynamic_breadth','nonbear_equal']")[['h','clock','policy','annual','dd','trades']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))

