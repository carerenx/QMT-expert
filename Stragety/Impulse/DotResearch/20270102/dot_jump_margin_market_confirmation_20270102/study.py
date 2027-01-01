from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_margin_market_confirmation_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='explanatory follow-up after seeing 2.6 candidate and early2020 mixed outcomes, not an independent new strategy. 38 native union historical events + 12 earlier true 2020 dates, all actual stock minute reset returns; full actual lagged stock breadth used, no same-day full-market lookahead.',frozen_rules='edge if raw 10am ETF short return in (2.5%,2.6%]; possible confirmation: prior full-market 5d breadth>=50%, current ETF morning return positive, and both, thresholds intuitive/fixed rather than tuned. Explore edge rejection only when prior breadth<50% or ETF morning<=0; compare always trade, reject every edge, reject when weak breadth, reject weak morning, reject both weak, reject either weak. No clock feedback claimed because these are reset cohort paths; need new independent data and full native simulation if useful.',evaluation='date mean across external groups, separate 2020 early actual and 2021–26, 3w/5w, normal/half real minute; counts and remove3 where meaningful; report state on every edge date, no selecting best by name.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (U/'result.json').exists():time.sleep(60)
B=pd.read_csv(U/'daily_breadth_aggregate.csv',parse_dates=['date']);B=B[B.excluded_group==-1].set_index('date').sort_index();cal=list(B.index);mp={str(x.date()):k for k,x in enumerate(cal)}
# Actual adjusted ETF public raw minute history; prior close ratio and 10am quote separate, no closing same-day input to decision.
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F']['510300'];sys=ns['sys'];import pyarrow.parquet as pq
T=pq.ParquetFile(R/'dot_etf_expansion_20270102/510300.parquet').read(columns=['timestamp','close']).to_pandas();T=T[T.timestamp.dt.strftime('%H:%M')=='10:00'];T['date']=T.timestamp.dt.normalize();ten=T.set_index('date').close
A=pd.read_csv(R/'dot_jump_threshold_verified_margin_20270102/date_aggregate.csv');H=pd.read_csv(R/'dot_jump_threshold_2020_verified_entitlement_20270102/date_aggregate.csv');Q=pd.concat([A.assign(cohort='2021_26'),H.assign(cohort='2020')],ignore_index=True);dates=sorted(Q.start.unique())
states=[]
for d in dates:
 j=mp[d];dt=cal[j];prev=cal[j-1];assert dt in ten.index and prev in F.index
 r=ten.loc[dt]*F.loc[dt,'adj']/F.loc[dt,'close']/F.loc[prev,'adj']-1
 p2=F.loc[prev,'adj']/F.loc[cal[j-3],'adj']-1;short=(1+r)*(1+p2)-1
 # 15m source not used here; actual 1m 10am quote and verified daily historical adjusted chain.
 W=Q[Q.start==d];assert np.max(abs(short-W.etf_short))<1e-6
 v=B.loc[prev];b5=float(v.b5);b20=float(v.b20);b1=float(v.b1);b3=float(v.b3);disp=float(v.dispersion);prior3=float(B.loc[cal[j-4],'b5'])
 states.append(dict(date=d,cohort=W.cohort.iloc[0],short=short,morning=r,prior2=p2,prior_b1=b1,prior_b3=b3,prior_b5=b5,prior_b20=b20,breadth_change3=b5-prior3,dispersion=disp,edge=.025<short<=.026,weak_breadth=b5<.5,weak_morning=r<=0))
S=pd.DataFrame(states);S.to_csv(O/'state_by_event.csv',index=False);Q=Q.merge(S,left_on='start',right_on='date',suffixes=('','_state'));assert Q.edge.equals(Q.margin.eq('2.5to2.6'))
V=Q[Q.valid].copy();rows=[]
for (cap,pr),T in V.groupby(['capital','pressure']):
 for scope,W in [('original',T[T.group=='original']),('external',T[T.group!='original']),('all',T)]:
  for cohort,X in [('all',W),('2020',W[W.cohort=='2020']),('2021_26',W[W.cohort=='2021_26']),('early',W[(W.start<'2024-01-01')&(W.cohort=='2021_26')]),('recent',W[W.start>='2024-01-01'])]:
   for pol,drop in [('always',np.zeros(len(X),bool)),('reject_edge',X.edge),('edge_weak_breadth',X.edge&X.weak_breadth),('edge_weak_morning',X.edge&X.weak_morning),('edge_both',X.edge&X.weak_breadth&X.weak_morning),('edge_either',X.edge&(X.weak_breadth|X.weak_morning))]:
    T0=X.copy();T0['candidate']=np.where(drop,0.,T0.ret_mark);T0['skip']=np.asarray(drop);D0=T0.groupby('start').agg(base=('ret_mark','mean'),candidate=('candidate','mean'),skip=('skip','max'));z=D0.candidate-D0.base
    if not len(z):continue
    rows.append(dict(capital=cap,pressure=pr,scope=scope,cohort=cohort,policy=pol,dates=len(z),skip_dates=int(D0.skip.sum()),base=D0.base.mean(),candidate=D0.candidate.mean(),delta=z.mean(),total_delta=z.sum(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,positive_inc=int((z>0).sum()),negative_inc=int((z<0).sum())))
A0=pd.DataFrame(rows);A0.to_csv(O/'summary.csv',index=False);S0=V[V.edge].groupby(['capital','pressure','start','cohort','group']).ret_mark.mean().reset_index();S0.to_csv(O/'edge_outcomes.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(dates=len(S),edges=int(S.edge.sum()),actual_source_sha=hashlib.sha256((U/'daily_breadth_aggregate.csv').read_bytes()).hexdigest(),all_paths=len(Q),valid_paths=len(V)),indent=2));print(S[S.edge].round(5).to_string(index=False),flush=True);print(A0[(A0.capital==50000)&(A0.pressure=='strict')&(A0.cohort.isin(['all','2020']))&(A0.scope!='all')].round(5).to_string(index=False),flush=True)

