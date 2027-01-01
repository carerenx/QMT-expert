from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_value_portfolio_20270102';O.mkdir(exist_ok=True)
SRC=R/'dot_pulse_capital_replay_20270102';audit=json.loads((SRC/'native_compare.json').read_text());assert audit['days']==1353 and audit['max_abs_nav_difference']<=1e-6
P={}
for c in [20000,30000,50000]:
 p=pd.read_csv(SRC/str(c)/'daily.csv').set_index('day');P[c]=p
G=pd.read_csv(R/'dot_quarterly_value_staggered_20270102'/'stagger_curves.csv');V20=pd.read_csv(R/'dot_value_20k_sleeve_20270102'/'stagger_curves.csv');V=pd.concat([G,V20],ignore_index=True);V=V[(V.policy=='nonbear_value')&(V.group!='original')&V.capital.isin([20000,30000,50000])]
folders={'original':'v64/data','E':'v73/E/data','F':'v73/F/data','C':'v73/C/data','D':'v73/D/data','V84':'v84/data','peer72':'audit72/peer/data'}
sets={}
for g,p in folders.items():
 a=pd.read_csv(R/p/'audit.csv',dtype={'code':str});sets[g]=set(a.loc[a.accepted,'code'])-{'510300'}
assert all(not sets['original']&sets[g] for g in sets if g!='original')
days=pd.Index(sorted(V.date.unique()));assert len(days)==1355 and days[0]=='2021-01-04' and days[-1]=='2026-08-06'
for c,p in P.items():
 assert list(p.index)==list(days[2:]);P[c]=p.reindex(days);P[c].loc[days[:2],['nav','cash']]=c;assert P[c][['nav','cash']].notna().all().all()
S=[];paths=[]
for (g,capital,slip,part),Q in V.groupby(['group','capital','slip','participation']):
 q=Q.set_index('date').reindex(days);assert q.nav.notna().all()
 pc=30000 if capital==20000 else 20000 if capital==30000 else 50000
 tot=pc+capital;p=P[pc];a=p.nav.to_numpy();b=q.nav.to_numpy();cashp=p.cash.to_numpy();cashb=q.cash.to_numpy()
 arms={'combined':(a+b,cashp+cashb),'pulse_cash':(a+capital,cashp+capital),'value_cash':(b+pc,cashb+pc)}
 if tot==50000:arms['pure_pulse']=(P[50000].nav.to_numpy(),P[50000].cash.to_numpy())
 # Pure slow at actual same 50k with same overall capacity/slip in same independent stock group.
 if tot==50000:
  ref=V[(V.group==g)&(V.capital==50000)&(V.slip==slip)&(V.participation==part)].set_index('date').reindex(days);assert ref.nav.notna().all();arms['pure_value']=(ref.nav.to_numpy(),ref.cash.to_numpy())
 rpa=np.r_[a[0]/pc-1,a[1:]/a[:-1]-1];rva=np.r_[b[0]/capital-1,b[1:]/b[:-1]-1]
 for name,(nav,cash) in arms.items():
  ret=np.r_[nav[0]/tot-1,nav[1:]/nav[:-1]-1]
  for per,m in [('early',days<'2024-01-01'),('recent',days>='2024-01-01'),('all',np.ones(len(days),bool))]:
   z=np.r_[1,np.cumprod(1+ret[m])];p0=rpa[m];v0=rva[m]
   S.append(dict(group=g,total_capital=tot,pulse_capital=pc,value_capital=capital,slip=slip,participation=part,policy=name,period=per,days=int(m.sum()),total=z[-1]-1,annual=z[-1]**(252/int(m.sum()))-1,dd=(z/np.maximum.accumulate(z)-1).min(),cash=float(np.mean(cash[m]/nav[m])),corr=float(np.corrcoef(p0,v0)[0,1]),simultaneous_loss=float(np.mean((p0<0)&(v0<0)))))
  paths.append(pd.DataFrame(dict(date=days,nav=nav,cash=cash,group=g,total_capital=tot,pulse_capital=pc,value_capital=capital,slip=slip,participation=part,policy=name)))
S=pd.DataFrame(S);S.to_csv(O/'summary.csv',index=False);Q=pd.concat(paths);Q.to_csv(O/'curves.csv',index=False)
A=S.groupby(['total_capital','pulse_capital','value_capital','slip','participation','policy','period']).agg(annual=('annual','mean'),dd=('dd','mean'),worst_ann=('annual','min'),worst_dd=('dd','min'),cash=('cash','mean'),corr=('corr','mean'),simultaneous_loss=('simultaneous_loss','mean')).reset_index();A.to_csv(O/'aggregate.csv',index=False)
X=S.pivot(index=['group','total_capital','pulse_capital','value_capital','slip','participation','period'],columns='policy',values=['annual','dd']).reset_index()
for kind in ['annual','dd']:
 for ref in ['pulse_cash','pure_pulse','pure_value']:
  if (kind,ref) in X:X[(kind,'delta_'+ref)]=X[(kind,'combined')]-X[(kind,ref)]
X.columns=['_'.join(str(x) for x in k if x) if isinstance(k,tuple) else k for k in X.columns];X.to_csv(O/'paired_summary.csv',index=False)
print(A.query("period=='all'")[['total_capital','pulse_capital','value_capital','slip','participation','policy','annual','dd','cash','corr']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(group_portfolio_cases=int(S[['group','total_capital','pulse_capital','value_capital','slip','participation']].drop_duplicates().shape[0]),days=len(days),external_groups=6,pulse_dates=1353,inputs={str(c):hashlib.sha256((SRC/str(c)/'daily.csv').read_bytes()).hexdigest() for c in [20000,30000,50000]}),indent=2))
