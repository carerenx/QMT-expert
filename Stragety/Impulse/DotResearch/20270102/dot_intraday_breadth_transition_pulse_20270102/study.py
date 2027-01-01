from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_intraday_breadth_transition_pulse_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
protocol=dict(mechanism='actual 10:00 traded-price breadth in other six disjoint historical stock pools, prior public full-market 5d breadth. Dip early repair = prior up5<=20% and 10am peer up>=50%; continuing shock = prior broad and peer up<=35%; otherwise mixed. Jump broad participation >=65%. Fixed no optimization, date-level actual minute outcomes.',diagnostic='same original stock target paths; factor tests only ideal return weights vs matched mean exposure; no claim of reallocated actual 100-lot orders unless independent evidence. Missing new stock 10am quotes bounded, not assumed negative.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit='m')
q=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str});q=q[q.qualified==1].drop_duplicates('start');assert len(q)==41;events=pd.DataFrame(dict(date=pd.to_datetime(q.start,format='%Y%m%d').dt.strftime('%Y-%m-%d'),mode=q['mode'])).sort_values('date');jday=[days.get_loc(x) for x in events.date];assert min(jday)>=20
groups={};data=[]
for g,f,n in folders:
 u=R/f;au=pd.read_csv(u/'audit.csv',dtype={'code':str});cc=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cc)==n;groups[g]=cc;acts=pd.read_csv(u/'actions.csv',dtype={'code':str})
 for c in cc:
  T=pq.ParquetFile(u/(c+'.pq')).read(columns=['timestamp','close','volume','turnover']);assert pd.DatetimeIndex(T['timestamp'].to_numpy()).equals(expected);p,v,a=[T[x].to_numpy().reshape(-1,241) for x in ['close','volume','turnover']];p=np.round(p,2);close=p[:,-1];ca=np.zeros(len(days));sp=np.ones(len(days));z=acts[acts.code==c]
  for x in z.itertuples():i=days.get_loc(x.date);ca[i]=x.cash;sp[i]=x.split
  ref=(np.r_[close[0],close[:-1]]-ca)/sp
  if c=='000728':ref[days.get_loc('2020-10-22')]=9.36
  if c=='600179':ref[days.get_loc('2020-12-07')]=5.09
  lr=np.log(close/ref);amt=a[:,:31].sum(1);med=pd.Series(amt).rolling(20).median().shift(1).to_numpy()
  for k,j in enumerate(jday):
   data.append(dict(date=events.date.iloc[k],mode=events['mode'].iloc[k],group=g,code=c,actual=v[j,30]>0,move=p[j,30]/ref[j]-1,prior5=float(np.expm1(lr[j-5:j].sum())),amt_ratio=amt[j]/med[j] if med[j]>0 else np.nan))
 print('real breadth',g,len(cc),flush=True)
B=pd.DataFrame(data);assert len(B)==972*41;B.to_csv(O/'local_stock_features.csv',index=False)
F=pd.read_csv(R/'dot_pulse_actual_breadth_source_20270102/features.csv');F=F[(F.scope=='full')&(F.kind=='all')].set_index('date');new=pd.read_csv(R/'dot_ths_external_late_rank_20270102/ranks_local.csv',dtype={'code':str});state=[]
for (date,mode),X in B.groupby(['date','mode']):
 for g in groups:
  W=X[(X.group!=g)&X.actual];b=float((W.move>0).mean());prior=float(F.loc[date,'up5']);label='early_repair' if mode=='dip' and prior<=.2 and b>=.5 else 'continuing_shock' if mode=='dip' and prior<=.2 and b<=.35 else 'dip_mixed' if mode=='dip' else 'jump_broad' if b>=.65 else 'jump_narrow';state.append(dict(date=date,mode=mode,group=g,n=len(W),breadth=b,prior5=prior,label=label,median10=float(W.move.median()),median_liq=float(W.amt_ratio.median()),uncertain=False))
prior=float(pd.read_csv(R/'dot_late_breadth_native_validation_20270102/breadth_audit.csv').iloc[0].up5)
for g in groups:
 W=new[new.group!=g];actual=W[W.reason=='ok'];unk=W[(W.actual==True)&(W.reason!='ok')];v=int((actual.ten/actual.reference>1).sum());den=len(actual)+len(unk);lo=v/den;hi=(v+len(unk))/den;label='early_repair' if prior<=.2 and lo>=.5 else 'continuing_shock' if prior<=.2 and hi<=.35 else 'dip_mixed';unc=(lo<.5<=hi or lo<=.35<hi) and prior<=.2
 state.append(dict(date='2026-11-19',mode='dip',group=g,n=len(actual),breadth=v/len(actual),prior5=prior,label=label if not unc else 'uncertain',median10=float((actual.ten/actual.reference-1).median()),median_liq=np.nan,uncertain=unc,breadth_lo=lo,breadth_hi=hi))
S=pd.DataFrame(state);S.to_csv(O/'states.csv',index=False)
# Existing audited actual stocks' continuous round outcomes, per group. Keep source execution problems out of paired strategy diagnostics.
out=[]
for name,mode in [('dot_actual_breadth_minute_budget_20270102','dip'),('dot_jump_stock_participation_20270102','jump')]:
 root=R/name;P=pd.read_csv(root/'rounds.csv');P=P[(P.variant=='base')&(P.pressure=='strict')];P=P[P.capital==50000] if 'capital' in P else P;P=P[P.settled];bad=root/'invalid_quotes.csv'
 if bad.exists():
  try:badids=set(pd.read_csv(bad).runid);P=P[~P.runid.isin(badids)]
  except pd.errors.EmptyDataError:pass
 for o in P.itertuples():out.append(dict(date=o.start,group=o.group,mode=mode,net=o.ret_mark,dd=o.dd,sample='historical'))
N=pd.read_csv(R/'dot_ths_external_late_replay_20270102/paths_summary.csv');N=N[(N.cash==50000)&(N.variant=='base')&(N.scenario=='base')&N.valid&N.settled.astype(bool)]
for o in N.itertuples():out.append(dict(date='2026-11-19',group=o.group,mode='dip',net=o.pct/100,dd=o.dd/100,sample='new'))
A=pd.DataFrame(out);A=A.merge(S,on=['date','mode','group'],validate='many_to_one');A.to_csv(O/'paired_state_outcomes.csv',index=False)
summary=[];gates=[]
for (sample,mode),X in A.groupby(['sample','mode']):
 for scope,Z in [('all',X),('original',X[X.group=='original']),('external',X[X.group!='original'])]:
  for per,W in [('all',Z),('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01'])]:
   if W.empty:continue
   for label,Y in W.groupby('label'):
    J=Y.groupby('date')[['net','dd']].mean();summary.append(dict(sample=sample,mode=mode,scope=scope,period=per,state=label,dates=len(J),net=J.net.mean(),dd=J.dd.mean(),trim3=np.sort(J.net)[:-3].mean() if len(J)>3 else np.nan))
   fac=np.where(W.label=='continuing_shock',.5,1.) if mode=='dip' else np.where(W.label=='jump_narrow',.5,1.)
   J=W.assign(factor=fac,scaled=W.net*fac).groupby('date')[['factor','scaled','net']].mean();delta=J.scaled-J.net*J.factor.mean();gates.append(dict(sample=sample,mode=mode,scope=scope,period=per,dates=len(J),factor=J.factor.mean(),base=J.net.mean(),net=J.scaled.mean(),same_risk=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(J)>3 else np.nan))
pd.DataFrame(summary).to_csv(O/'state_summary.csv',index=False);G=pd.DataFrame(gates);G.to_csv(O/'policy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(historical_stock_paths=len(B),state_rows=len(S),outcomes=len(A),dates=A.date.nunique(),new_breadth_uncertain=int(S[S.date=='2026-11-19'].uncertain.sum()),source='real actual minute10 stock prices, prior snapshot breadth, original actual minute outcomes; one new time date only'),indent=2));print(S[S.date=='2026-11-19'].round(4).to_string(index=False));print(G[G.period=='all'].round(4).to_string(index=False),flush=True)

