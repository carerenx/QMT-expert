from pathlib import Path
import numpy as np,pandas as pd,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';FUND=R/'dot_fundamental_20270102';OUT=R/'dot_earnings_event_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
p=FUND/'profit_sheet.parquet';meta=json.loads((FUND/'source.json').read_text());assert hashlib.sha256(p.read_bytes()).hexdigest()==next(x['lfs']['oid'] for x in meta['files'] if x['path'].endswith(p.name))
P=pq.read_table(p).to_pandas();P['end']=pd.to_datetime(P.end_date,format='%Y%m%d');P['pub']=pd.to_datetime(P[['ann_date','f_ann_date']].max(axis=1),format='%Y%m%d')
P=P[P.end.dt.month.isin([3,6,9,12]) & (P.pub>=P.end) & np.isfinite(P.revenue)&np.isfinite(P.n_income)].sort_values(['ts_code','end','pub'])
cur=P.drop_duplicates(['ts_code','end'],keep='first').copy();cur=cur[cur.pub>=pd.Timestamp('2020-01-01')];cur['prev_end']=cur.end-pd.DateOffset(years=1)
cur['event_id']=np.arange(len(cur));prev=P[['ts_code','end','pub','revenue','n_income']].rename(columns={'end':'prev_end','pub':'prev_pub','revenue':'prev_revenue','n_income':'prev_income'})
J=cur.merge(prev,on=['ts_code','prev_end']);J=J[J.prev_pub<J.pub].sort_values(['event_id','prev_pub']).drop_duplicates('event_id',keep='last');J=J[J.prev_revenue>0]
J['rev_growth']=J.revenue/J.prev_revenue-1;J['profit_change']=(J.n_income-J.prev_income)/J.prev_revenue
assert (J.prev_pub<J.pub).all();Cmap={x[3:]+'.'+x[:2].upper():i for i,x in enumerate(C)};J['k']=J.ts_code.map(Cmap);J=J.dropna(subset=['k']);J.k=J.k.astype(int)
J['entryclock']=d.searchsorted(J.pub,side='right');J['base']=d.searchsorted(J.pub,side='left')-1;J=J[(J.base>=0)&(J.entryclock<len(d))&np.isfinite(J.rev_growth)&np.isfinite(J.profit_change)]
J=J.sort_values(['entryclock','k','pub','end']).drop_duplicates(['entryclock','k'],keep='last')
# At each decision, use latest report first made available strictly prior to day; age <=10 sessions.
events={int(j):X for j,X in J.groupby('entryclock')};D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20);ec=etf.adj.to_numpy()
rt,filled,settled=labels[12];paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for clock in [0,6]:
 for j in range(anchor+clock,len(d)-18,13):
  if d[j]>J.pub.max()+pd.Timedelta(days=21):continue
  new=[events[i] for i in range(j-10,j+1) if i in events]
  if not new:continue
  X=pd.concat(new).sort_values(['k','entryclock','pub','end']).drop_duplicates('k',keep='last')
  X=X[eligible[j,X.k] & np.isfinite(hc[j,X.k]) & np.isfinite(hc[X.base,X.k])].copy()
  X['reaction']=hc[j,X.k]/hc[X.base,X.k]-ec[j]/ec[X.base]
  for g in range(5):
   peer=eligible[j]&(G!=g)&np.isfinite(r20[j]);V=X[G[X.k]==g].copy()
   if peer.sum()<300 or len(V)<5:continue
   breadth=float((r20[j,peer]>0).mean());e=er20.iloc[j];st='bull' if e>0 and breadth>=.60 else 'bear' if e<0 and breadth<=.40 else 'mixed'
   V['rank']=V[['rev_growth','profit_change']].rank(pct=True).mean(axis=1);V=V.sort_values(['rank','k'],ascending=[False,True])
   H=V[(V.rev_growth>0)&(V.profit_change>0)];A=dict(high=H.k.head(5).to_numpy(),bottom=V.k.tail(5).to_numpy(),confirm=H[H.reaction>0].k.head(5).to_numpy(),unconfirmed=H[H.reaction<=0].k.head(5).to_numpy(),react=V.sort_values(['reaction','k'],ascending=[False,True]).k.head(5).to_numpy(),events=V.k.to_numpy())
   ef=etf.adj_open.iloc[j+13]/etf.adj_open.iloc[j+1]-1-.002;whole=float(rt[j,A['events']].mean());choices={k:k for k in A};choices['regime']='confirm' if st=='bull' else 'unconfirmed' if st=='mixed' else 'cash'
   choices['filtered_high']='high' if st!='bear' else 'cash';choices['filtered_confirm']='confirm' if st!='bear' else 'cash'
   for pol,arm in choices.items():
    a=A.get(arm,np.array([],int));exp=1 if arm=='events' else len(a)/5;net=float(rt[j,a].mean())*exp if len(a) else 0.
    paths.append(dict(clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=arm,n_events=len(V),n=len(a),invested=exp,net=net,matched_etf=ef*exp,matched_events=whole*exp,filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (clock,policy),W in P.groupby(['clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','matched_etf','matched_events','invested']].mean().sort_index();a=Q.net-Q.matched_etf
   out.append(dict(clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),event_alpha=(Q.net-Q.matched_events).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim3_event=np.sort(Q.net-Q.matched_events)[:-3].mean() if len(a)>3 else np.nan,n_seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
state=P.groupby(['clock','policy','state','date'])[['net','matched_etf','matched_events','invested']].mean().reset_index().groupby(['clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('matched_etf','mean'),events=('matched_events','mean'),invested=('invested','mean')).reset_index();state.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL'")[['clock','policy','period','dates','invested','net','alpha','event_alpha','trim3','trim3_event']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(events=len(J),dates=J.pub.nunique(),min_pub=str(J.pub.min()),max_pub=str(J.pub.max()),codes=J.k.nunique(),max_signal=P.date.max(),paths=len(P)),indent=2))
