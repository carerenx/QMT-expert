from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_pulse_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_cffex_market_features_20270102';F=pd.read_csv(U/'pulse_features.csv');assert len(F)==76
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);E=ns['F']['510300'];rv=np.log(E.adj).diff().rolling(20).std()*np.sqrt(242);F['prior']=F.date;F['date']=[str(d[d.get_loc(pd.Timestamp(x))+1].date()) for x in F.prior];F['rv20']=rv.reindex(pd.to_datetime(F.prior)).to_numpy();F['iv']=F['IO_settle_0.02_atm30'];F['iv_close']=F['IO_close_0.02_atm30'];F['variance_iv']=F['IO_settle_0.02_variance30'];F['premium']=F.iv/F.rv20;F['basis_gap']=F.IC_basis30-F.IF_basis30
masks={'iv_rv_gt1':(F.iv.notna()&F.rv20.notna(),F.premium>=1),'iv_rv_gt1_25':(F.iv.notna()&F.rv20.notna(),F.premium>=1.25),'iv_above25':(F.iv.notna(),F.iv>=.25),'variance_iv_rv_gt1':(F.variance_iv.notna()&F.rv20.notna(),F.variance_iv>=F.rv20),'if_discount':(F.IF_basis30.notna(),F.IF_basis30<0),'ic_deeper_discount':(F.basis_gap.notna(),F.basis_gap<0),'if_curve_down':(F.IF_slope_annual.notna(),F.IF_slope_annual<0)}
for n,(v,q) in masks.items():F[n]=q&v;F[n+'_valid']=v
F.to_csv(O/'features.csv',index=False);out=[];T=[]
def evaluate(P,name):
 P=P.merge(F[['date']+list(masks)+[n+'_valid' for n in masks]],on='date',validate='many_to_one');T.append(P.assign(sample=name))
 for (cap,group,mode),W in P.groupby(['capital','group','mode']):
  for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
   for m in masks:
    Q=V[V[m+'_valid']].groupby('date').agg({'net':'mean',m:'first'})
    if Q.empty:continue
    for yes in [True,False]:
     flag=Q[m]==yes;v=Q.net;delta=v*(flag-flag.mean());sel=v[flag]
     out.append(dict(sample=name,capital=cap,group=group,mode=mode,period=per,policy=m,kept=yes,dates=len(v),selected=int(flag.sum()),full=v.mean(),selected_net=sel.mean(),same_risk_delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,selected_trim3=np.sort(sel)[:-3].mean() if len(sel)>3 else np.nan))
P=pd.read_csv(R/'dot_v193_breadth_continuous_20270102'/'episode_aggregate.csv');P=P[(P.policy=='base')&P['mode'].isin(['dip','jump'])].rename(columns={'day':'date'});P['group']='native';evaluate(P[['date','capital','group','mode','net']],'native_stage')
for name,path,mode in [('qualified_dip','dot_actual_breadth_minute_budget_20270102','dip'),('qualified_jump','dot_jump_stock_participation_20270102','jump'),('2020','dot_actual_breadth_2020_minute_budget_20270102',None)]:
 P=pd.read_csv(R/path/'rounds.csv');P=P[(P.variant=='base')&(P.pressure=='strict')]
 if 'capital' not in P:P['capital']=50000
 if 'mode' not in P:P['mode']=mode
 if mode:P=P[P['mode']==mode]
 P=P[P.capital==50000].copy();P['group']=np.where(P.group=='original','original','external');P=P.rename(columns={'start':'date','ret_mark':'net'});evaluate(P[['date','capital','group','mode','net']],name)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.concat(T,ignore_index=True).to_csv(O/'event_aggregate.csv',index=False)
pairs=F[F.iv.notna()&F.iv_close.notna()];s=dict(dates=len(F),atm_pairs=len(pairs),median_atm_abs_diff=float(abs(pairs.iv-pairs.iv_close).median()),max_atm_abs_diff=float(abs(pairs.iv-pairs.iv_close).max()),atm_corr=float(pairs.iv.corr(pairs.iv_close)),rate_sensitivity_median=float(abs(F['IO_settle_0.00_atm30']-F['IO_settle_0.04_atm30']).median()),paths=sum(len(x) for x in T),source_sha=hashlib.sha256((U/'pulse_features.csv').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(s,indent=2));print(s)
print(S.query("sample=='native_stage' and capital==50000 and period=='all' and kept==True")[['mode','policy','dates','selected','full','selected_net','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(S.query("sample!='native_stage' and period=='all' and group=='external' and kept==True")[['sample','mode','policy','dates','selected','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

