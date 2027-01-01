from pathlib import Path
import pandas as pd,numpy as np,json,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_adjustment_reference_full_20270102';U=R/'dot_all_monthly_universe_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));valid=A['valid'];close=A['close'];ref=Z['ref'];F=pd.read_csv(O/'reference_evidence_local.csv');sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
G=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();G=G[(G.category==1)&G.market.isin([0,1])].copy();G['code0']=np.where(G.market==1,'sh.','sz.')+G.code;G['date']=pd.to_datetime(G.datetime.astype(str),format='%Y%m%d');out=[]
for x in F.itertuples():
 k=cm[x.code];i=d.get_loc(pd.Timestamp(x.date));ii=np.flatnonzero(valid[:i,k]);prev=float(close[ii[-1],k]);actual=x.actual_reference;infer=x.new_reference
 tol=.0051;old=abs(prev-infer)<tol;act=abs(prev-actual)<tol;err=x.new_err>.001;kind='accurate'
 if err:kind='missed_reference' if old and not act else 'spurious_reference' if act and not old else 'different_action_amount' if not old and not act else 'tick_difference'
 g=G[(G.code0==x.code)&(abs((G.date-pd.Timestamp(x.date)).dt.days)<=10)]
 out.append(dict(code=x.code,date=x.date,scope=x.scope,kind=kind,previous_raw=prev,actual_ref=actual,inferred_ref=infer,new_err=x.new_err,old_err=x.old_err,near_action_rows=len(g),same_day_actions=int((g.date==pd.Timestamp(x.date)).sum()),prev_valid=str(d[ii[-1]].date()),delta_days=int((d[i]-d[ii[-1]]).days),action_dates=';'.join(g.date.dt.strftime('%Y-%m-%d')),action_fields=';'.join(str(tuple(x0)) for x0 in g[['hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben']].to_numpy())))
Q=pd.DataFrame(out);Q.to_csv(O/'root_cause_local.csv',index=False);S=Q.groupby(['scope','kind']).agg(records=('code','size'),same_day=('same_day_actions','sum'),avg_error=('new_err','mean')).reset_index();S.to_csv(O/'root_cause_summary.csv',index=False);print(S.to_string(index=False));print(Q[(Q.scope=='large')&(Q.kind!='accurate')][['code','date','kind','previous_raw','actual_ref','inferred_ref','action_dates','action_fields']].to_string(index=False))


