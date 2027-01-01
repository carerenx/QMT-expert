from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_funding_stress_pulse_20270102';O.mkdir(exist_ok=True);U=R/'dot_repo_cash_overlay_20270102'
Q={k:pd.read_csv(U/(k+'_daily.csv'),index_col=0,parse_dates=[0]).close for k in ['GC001','R001','GC002','R002']};d=Q['GC001'].index;assert all(q.index.equals(d) for q in Q.values())
# Overnight funding pressure: previous day real rates relative to prior 60 trading day median; common exchange, and term-slope stress.
r=(Q['GC001']+Q['R001'])/2;term=(Q['GC002']+Q['R002'])/2;z=(r-r.rolling(60,min_periods=40).median().shift(1)).shift(1);spread=(r-term).shift(1)
hi=z.rolling(120,min_periods=100).quantile(.8).shift(1);lo=z.rolling(120,min_periods=100).quantile(.2).shift(1);sh=spread.rolling(120,min_periods=100).quantile(.8).shift(1)
F=pd.DataFrame(dict(stress=z,low=lo,high=hi,slope=spread,slope_high=sh),index=d);F['state']=np.where(z>=hi,'high',np.where(z<=lo,'low','mid'));F['slope_stress']=spread>=sh;F['valid']=F[['stress','low','high','slope','slope_high']].notna().all(axis=1);F.index.name='date';F.to_csv(O/'state_audit.csv')
p=R/'v319/paths.csv';P=pd.read_csv(p);assert len(P)==656 and P.groupby(['cash','scenario']).size().eq(41).all();P['date']=pd.to_datetime(P.start.astype(str),format='%Y%m%d');P=P.merge(F.reset_index(),on='date',validate='many_to_one');assert P.valid.all();P['net_ret']=P.net/P.cash;P['gross_ret']=P.gross/P.cash;P['period']=np.where(P.date<'2024-01-01','early','recent')
# Hypothesis funding stress amplifies systemic dip rebound, but suppresses chase-up; evaluate both, not select in hindsight.
rows=[];states=[]
for keys,V in P.groupby(['cash','scenario','mode']):
 for period,W in [('all',V),('early',V[V.period=='early']),('recent',V[V.period=='recent'])]:
  for pol,scale in [('original',np.ones(len(W))),('skip_funding_high',np.where(W.state=='high',0,1)),('half_funding_high',np.where(W.state=='high',.5,1)),('skip_term_inversion',np.where(W.slope_stress,0,1))]:
   r=W.net_ret.to_numpy()*scale;delta=r-W.net_ret.to_numpy();rows.append(dict(zip(['cash','scenario','mode'],keys),period=period,policy=pol,dates=len(W),exposure=scale.mean(),net=r.mean(),delta=delta.mean(),delta_trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,trim3=np.sort(r)[:-3].mean() if len(r)>3 else np.nan))
  for st,Z in W.groupby('state'):
   r=Z.net_ret.to_numpy();states.append(dict(zip(['cash','scenario','mode'],keys),period=period,state=st,dates=len(Z),net=r.mean(),median=np.median(r),trim3=np.sort(r)[:-3].mean() if len(r)>3 else np.nan,gross=Z.gross_ret.mean()))
S=pd.DataFrame(rows);S.to_csv(O/'policy_summary.csv',index=False);pd.DataFrame(states).to_csv(O/'state_summary.csv',index=False);P[['date','cash','mode','scenario','state','stress','slope','slope_stress','net_ret']].to_csv(O/'event_paths.csv',index=False)
# External actual ETF price, continuous net-turnover timing after current close (funding previous close to ensure same signal timing as native).
ns={};E=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(E.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);pols={};C=[];sums=[]
for c in ['510300','510500','159915','588000']:
 f=ns['F'][c].reindex(d);m=f.adj.pct_change(20);rr=f.adj_open.shift(-1)/f.adj_open-1;start=d.searchsorted('2021-01-01');valid=F.valid&f.adj.notna()
 pols={'hold':valid,'nonbear':(m>0)&valid,'nonbear_no_funding':(m>0)&(F.state!='high')&valid,'nonbear_no_slope':(m>0)&~F.slope_stress&valid,'bear_funding_stress':(m<=0)&(F.state=='high')&valid,'bear_funding_low':(m<=0)&(F.state=='low')&valid}
 for pol,signal in pols.items():
  for fee in [.001,.002]:
   p0=signal.shift(1,fill_value=False).astype(float);p0.iloc[:start]=0;pos=p0.where(rr.notna(),0);chg=pos.diff().abs().fillna(pos.abs());ret=pos*rr.fillna(0)-fee*chg;C.append(pd.DataFrame(dict(date=d,code=c,policy=pol,fee=fee,pos=pos,net=ret)))
   for per,mask in [('early',(d>=d[start])&(d<pd.Timestamp('2024-01-01'))),('recent',(d>=pd.Timestamp('2024-01-01'))&(d<=pd.Timestamp('2026-08-20'))),('late',d>pd.Timestamp('2026-08-20')),('all',d>=d[start])]:
    x=ret.loc[mask];eq=np.r_[1,np.cumprod(1+x)];sums.append(dict(code=c,policy=pol,fee=fee,period=per,days=len(x),annual=eq[-1]**(252/len(x))-1,total=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),exposure=pos.loc[mask].mean(),changes=chg.loc[mask].sum()))
T=pd.DataFrame(sums);T.to_csv(O/'continuous_summary.csv',index=False);pd.concat(C).to_csv(O/'continuous_paths.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_days=len(d),native_paths=len(P),native_dates=P.date.nunique(),accounts=len(T),native_sha=hashlib.sha256(p.read_bytes()).hexdigest(),funding_sources_sha=hashlib.sha256((U/'source_manifest.json').read_bytes()).hexdigest()),indent=2))
print(S.query("cash==50000 and scenario=='base'")[['mode','period','policy','dates','exposure','net','delta','delta_trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True);print(T.query("code=='510300' and fee==.001")[['policy','period','annual','dd','exposure']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

