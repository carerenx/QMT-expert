from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_derivatives_weekly_state_policy_20270102';O.mkdir(exist_ok=True)
Fdir=R/'dot_cffex_market_features_20270102';Sdir=R/'dot_cffex_skew_term_20270102';src=R/'dot_weekly_state_transition_20270102'
protocol=dict(state='3 votes: IO close IV30 minus lagging realized20 positive; actual close IV30-IV60 positive; IF basis30 below own prior 252-day median. Fear all three or two; calm none; mixed one. All required observed, no imputation.',mechanism='fixed input state map vs same price/breadth state-only map, no tuning; next session entry and already fixed 5/10/20d paths. Fear + repair highvol, other fear lowvol except bear cash; calm persistent bull momentum; all other nonbear lowvol. Compare price-only repair highvol, persistent bull momentum, nonbear lowvol. Separately exposure-only rule half risk in fear using same price strategy/cash.',benchmarks='state-only / ETF / cash, same exact available dates and groups, date-level tail and bootstrap 10/20 dated blocks',sample='early 2020-23, 2024-Aug2026, truly later to Dec2026, 7 annual slices; no selection with full future returns')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
end=time.time()+7200
while not ((Fdir/'full_result.json').exists() and (Sdir/'full_result.json').exists()):
 if time.time()>end:raise RuntimeError('actual source feature wait expired')
 time.sleep(20)
F=pd.read_csv(Fdir/'full_features.csv',parse_dates=['date']).set_index('date').sort_index();T=pd.read_csv(Sdir/'full_features.csv',parse_dates=['date']).set_index('date').sort_index();assert F.index.is_unique and F.index.equals(T.index)
n={};q=R/'dot_etf_new_time_20270102/study.py';exec(compile(q.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf_daily','exec'),n);E=n['F']['510300'];V=pd.DataFrame(index=F.index);V['rv']=np.log(E.adj).diff().rolling(20).std()*np.sqrt(252);V['iv']=F['IO_close_0.02_atm30'];V['inversion']=T.close_inversion;V['basis']=F.IF_basis30;V['basis_median']=V.basis.rolling(252,min_periods=126).median().shift(1);V['skew']=T.close_skew30;V['valid']=V[['rv','iv','inversion','basis','basis_median']].notna().all(1)
V['votes']=(V.iv>V.rv).astype(int)+(V.inversion>0).astype(int)+(V.basis<V.basis_median).astype(int);V['deriv_state']=np.where(~V.valid,'missing',np.where(V.votes>=2,'fear',np.where(V.votes==0,'calm','mixed')))
P=pd.read_csv(src/'paths.csv');keys=['h','clock','w','date','entry','exit','group','state','transition'];M=P.pivot(index=keys,columns='policy',values='net').reset_index();M=M.merge(P.groupby(keys).etf.first().reset_index(),validate='one_to_one');M['date']=pd.to_datetime(M.date);M=M.merge(V.reset_index()[['date','deriv_state','votes','valid']],on='date',how='left',validate='many_to_one');M=M[M.valid.fillna(False)].copy();M['cash']=0.
M['price_state']=np.select([M.transition=='repair',M.transition=='persistent_bull',M.state!='bear'],[M.highvol,M.momentum20,M.lowvol],0.)
M['deriv_map']=np.select([(M.deriv_state=='fear')&(M.transition=='repair'),(M.deriv_state=='calm')&(M.transition=='persistent_bull'),M.state!='bear'],[M.highvol,M.momentum20,M.lowvol],0.)
M['deriv_half']=M.price_state*np.where(M.deriv_state=='fear',.5,1.)
M['etf_half']=M.etf*np.where(M.deriv_state=='fear',.5,1.)
M['etf_matched']=M.etf*np.where(M.state!='bear',1.,0.)
pol=['price_state','deriv_map','deriv_half','etf_half','etf','etf_matched','cash']
Q=M.groupby(['h','clock','date','entry','exit'])[pol].mean().reset_index();states=M.groupby(['date','deriv_state']).size().reset_index(name='group_rows');states.to_csv(O/'state_dates.csv',index=False);rows=[];B=[]
def bootstrap(z,block):
 n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(3000,int(np.ceil(n/block))))[:,:,None]+np.arange(block))%n).reshape(3000,-1)[:,:n];b=z[ix].mean(1);return np.quantile(b,[.025,.975])
for (h,c),X in Q.groupby(['h','clock']):
 for per,Z in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('new',X[X.date>'2026-08-06'])]+[(str(y),X[X.date.dt.year==y]) for y in range(2020,2027)]:
  if Z.empty:continue
  for k in pol:
   z=Z[k].to_numpy();base='etf' if k.startswith('etf') else 'price_state';delta=z-Z[base].to_numpy();tail=lambda v:float(np.mean(np.sort(v)[:max(1,int(np.ceil(len(v)*.1)))]))
   rows.append(dict(h=h,clock=c,period=per,policy=k,dates=len(z),net=z.mean(),base=base,delta=delta.mean(),tail10=tail(z),base_tail10=tail(Z[base].to_numpy()),trim3=np.sort(delta)[:-3].mean() if len(z)>3 else np.nan,min=z.min(),loss=(z<0).mean()))
   if per=='all' and k in ['deriv_map','deriv_half','etf_half']:
    for b in [10,20]:
     lo,hi=bootstrap(delta,b);B.append(dict(h=h,clock=c,policy=k,dates=len(z),block=b,delta=delta.mean(),lo=lo,hi=hi))
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(B).to_csv(O/'paired_block.csv',index=False)
# Conditional response by state, use date-level rather than five groups as independent observations.
Y=[]
for (h,c,state),X in M.groupby(['h','clock','deriv_state']):
 for k in ['highvol','lowvol','reversal5','momentum20','lowturn']:
  z=X.groupby('date')[[k,'etf']].mean();delta=z[k]-z.etf;Y.append(dict(h=h,clock=c,state=state,arm=k,dates=len(z),net=z[k].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(z)>3 else np.nan,tail10=np.sort(z[k])[:max(1,int(np.ceil(len(z)*.1)))].mean()))
pd.DataFrame(Y).to_csv(O/'conditional.csv',index=False);(O/'result.json').write_text(json.dumps(dict(date_count=M.date.nunique(),daily_valid=int(V.valid.sum()),daily_states=V.deriv_state.value_counts().to_dict(),weekly_states=M.drop_duplicates('date').deriv_state.value_counts().to_dict(),features_sha=hashlib.sha256((Fdir/'full_features.csv').read_bytes()).hexdigest(),skew_sha=hashlib.sha256((Sdir/'full_features.csv').read_bytes()).hexdigest()),indent=2))
print(S[(S.period=='all')&S.policy.isin(['deriv_map','deriv_half','etf_half'])].round(4).to_string(index=False),flush=True)

