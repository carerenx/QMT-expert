from pathlib import Path
import pandas as pd,numpy as np,json,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cross_exchange_credit_rotation_20270102';O.mkdir(exist_ok=True);SZ=R/'dot_szse_margin_source_20270102';SH=R/'dot_exchange_margin_20270102'
protocol=dict(definition='previous published Shanghai and Shenzhen actual financing balances, 20-session growth SZ-SH. Relative financing strength extreme above prior 120d 80th percentile/below 20th; use only relative strength direction, separate momentum and contrarian hypotheses.',execution='large ETF 510300, mid 510500, small 159845; only equity exposures, ETF daily next open; costs .002 per reset, weekly rebalance continuous .001 per side on turnover; 5/12/20d two clocks; compare equal 3, price relative rule, credit relation',missing='do not interpolate official source or roll across missing exact trading days',periods='2021-23, 2024-Aug2026, new late 2026; date-level block pair and equal exposure')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (SZ/'source_manifest.json').exists():time.sleep(30)
raw=(SH/'sse_summary_raw.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==json.loads((SH/'source.json').read_text())['sha256'];Q=json.loads(raw);q=pd.DataFrame(Q.get('result') or Q['pageHelp']['data']);q['date']=pd.to_datetime(q.opDate,format='%Y%m%d');q=q.set_index('date').sort_index()
s=pd.read_csv(SZ/'daily_summary.csv',parse_dates=['date']).set_index('date').sort_index();man=json.loads((SZ/'source_manifest.json').read_text());assert len(man)==1697 and s.index.is_unique
for x in man:
 p=SZ/'raw'/(x['date']+'.json');assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256']
n={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf_data','exec'),n);F=n['F'];d=F['510300'].index
D=pd.DataFrame(index=d);D['sh']=q.rzye.astype(float).reindex(d);D['sz']=s.finance_balance_100m.reindex(d)*1e8
for k in ['sh','sz']:D[k+'_known']=D[k].shift(1);D[k+'_g20']=D[k+'_known'].pct_change(20,fill_method=None)
D['credit']=D.sz_g20-D.sh_g20;D['lo']=D.credit.rolling(120,min_periods=100).quantile(.2).shift(1);D['hi']=D.credit.rolling(120,min_periods=100).quantile(.8).shift(1);D['valid']=D[['credit','lo','hi']].notna().all(1);D['credit_state']=np.where(D.credit>D.hi,'sz_leads',np.where(D.credit<D.lo,'sh_leads','neutral'));D['both_delev']=(D.sz_g20<0)&(D.sh_g20<0)
names=['510300','510500','159845'];close=pd.concat([F[c].adj.reindex(d).rename(c) for c in names],axis=1);op=pd.concat([F[c].adj_open.reindex(d).rename(c) for c in names],axis=1);mom=close.pct_change(20,fill_method=None);spread=mom.iloc[:,2]-mom.iloc[:,0]
weights={}
for k in ['equal','credit_momentum','credit_reversal','price_momentum','price_reversal','credit_price_agree']:
 W=np.full((len(d),3),1/3.)
 for j,z in enumerate(D.itertuples()):
  if k=='equal':continue
  cr=1 if z.credit_state=='sz_leads' else -1 if z.credit_state=='sh_leads' else 0;pr=1 if spread.iloc[j]>0 else -1 if spread.iloc[j]<0 else 0
  v=cr if k=='credit_momentum' else -cr if k=='credit_reversal' else pr if k=='price_momentum' else -pr if k=='price_reversal' else cr if cr==pr else 0
  if v:W[j]=[0,0,1] if v>0 else [1,0,0]
 weights[k]=W
# Cross-section equal-risk exposure maintained at 100%; no financing.
pol=list(weights);events=[]
first=np.flatnonzero(np.isfinite(op.to_numpy()).all(1)&np.isfinite(spread.to_numpy())); assert len(first)>0; start=max(d.searchsorted('2021-01-01'),int(first[0])); assert np.isfinite(op.iloc[start:].to_numpy()).all()
for h in [5,12,20]:
 for clock in [0,h//2]:
  for j in range(start+clock,len(d)-h-1,h+1):
   if not D.valid.iloc[j] or not np.isfinite(spread.iloc[j]):continue
   rv=(op.iloc[j+1+h]/op.iloc[j+1]-1).to_numpy();assert np.isfinite(rv).all()
   for k,w in weights.items():events.append(dict(h=h,clock=clock,date=str(d[j].date()),state=D.credit_state.iloc[j],both_delev=bool(D.both_delev.iloc[j]),policy=k,net=float(w[j]@rv-.002),small_large=float(rv[2]-rv[0])))
E=pd.DataFrame(events);E.to_csv(O/'events_aggregate.csv',index=False);rows=[]
for (h,c),X in E.groupby(['h','clock']):
 for per,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('new',X[X.date>'2026-08-06'])]:
  for state,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   A=Z.pivot(index='date',columns='policy',values='net')
   for k in pol:
    delta=A[k]-A.equal;rows.append(dict(h=h,clock=c,period=per,state=state,policy=k,dates=len(A),net=A[k].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,positive=(delta>0).mean()))
S=pd.DataFrame(rows);S.to_csv(O/'event_summary.csv',index=False)
# Weekly actual close decision, execution next open, drift weights, no trade on missing source; common dates.
signals=pd.Series(d,index=d).groupby(d.to_period('W-FRI')).max();ix=d.get_indexer(signals);trade={j+1:j for j in ix if j>=start and j+1<len(d) and D.valid.iloc[j]};out=[];ret=(op.shift(-1)/op-1).to_numpy();curves=[]
for k,W in weights.items():
 w=np.zeros(3);nav=1.;curve=[];turn=[]
 for j in range(start,len(d)-1):
  prev=nav
  if j in trade:
   targ=W[trade[j]];chg=float(np.abs(w-targ).sum());nav*=1-.001*chg;w=targ.copy()
  else:chg=0.
  rv=ret[j];assert np.isfinite(rv).all();gross=1+float(w@rv);nav*=gross;w=w*(1+rv)/gross
  curve.append(nav/prev-1);turn.append(chg)
 z=pd.Series(curve,index=d[start:-1]);u=pd.Series(turn,index=z.index)
 for per,v in [('all',z),('early',z[z.index<'2024-01-01']),('recent',z[(z.index>='2024-01-01')&(z.index<='2026-08-06')]),('new',z[z.index>'2026-08-06'])]:
  eq=np.r_[1,np.cumprod(1+v)];out.append(dict(policy=k,period=per,days=len(v),total=eq[-1]-1,annual=eq[-1]**(252/len(v))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),turnover=float(u.reindex(v.index).sum())))
T=pd.DataFrame(out);T.to_csv(O/'continuous_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(actual_sh_dates=int(D.sh.notna().sum()),actual_sz_dates=int(D.sz.notna().sum()),joint_dates=int((D.sh.notna()&D.sz.notna()).sum()),missing_sz_dates=list(D.index[D.sz.isna()].strftime('%Y-%m-%d')),signal_dates=int(D.valid.sum()),events=len(E),weekly_decisions=len(trade),source_sha=hashlib.sha256((SZ/'source_manifest.json').read_bytes()).hexdigest()),indent=2))
print(T.round(4).to_string(index=False));print(S[(S.period=='all')&(S.state=='all')].round(4).to_string(index=False),flush=True)

