from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_divergence_etf_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_size_cohort_breadth_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='transparent prior-month size cohorts, real actual stock breadth and 510300/510500 ETF historical prices. Cohorts are not official members; broad size participation proxy. Long-only market-state divergence policy: large lead if b20_large-b20_mid>=10pp and large b20>=50%, corresponding ETF prior20>0; mid mirror. Both broad if both b20>=60% and price trend positive, equal300/500; both weak or mixed cash. Repair override if either cohort prior five-session min b5<=20%, current b5>=50% and own ETF5>0: choose largest improvement. Compare price-only, same active price leader, same active ETF300, equal ETF two, cash. Fixed 5/12/20 horizons, two non-overlap clocks and fresh locked. Actual next open proxy, .2/.4% costs, no tuning; preserve late after Aug6.',note='same-active control isolates ETF selection from less market exposure; no fake integer fills.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));B=pd.read_csv(P/'cohort_breadth.csv');F=pd.read_csv(U/'daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].set_index('date');D=F.index.tolist();d=pd.to_datetime(D);C=['large','mid'];b5=B[B.h==5].pivot(index='date',columns='cohort',values='breadth').reindex(D)[C].to_numpy();b20=B[B.h==20].pivot(index='date',columns='cohort',values='breadth').reindex(D)[C].to_numpy();prev=pd.DataFrame(b5).shift(1).rolling(5,min_periods=5).min().to_numpy()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=[ns['F'][c].reindex(d) for c in ['510300','510500']];p5=np.array([x.adj.pct_change(5).to_numpy() for x in E]).T;p20=np.array([x.adj.pct_change(20).to_numpy() for x in E]).T;op=np.array([x.adj_open.to_numpy() for x in E]).T
rows=[];states=[];lock={};previous=None
for j,date in enumerate(D):
 if j<65 or not np.isfinite(np.r_[b5[j],b20[j],prev[j]]).all():continue
 b=b20[j];x=p20[j];p=int(np.argmax(x));price=p if x[p]>0 else -1;old=b5[j]-prev[j];repair=(prev[j]<=.2)&(b5[j]>=.5)&(p5[j]>0);r=int(np.argmax(np.where(repair,old,-np.inf))) if repair.any() else -1
 if b[0]-b[1]>=.1 and b[0]>=.5 and x[0]>0:state='large_lead';a=0
 elif b[1]-b[0]>=.1 and b[1]>=.5 and x[1]>0:state='mid_lead';a=1
 elif (b>=.6).all() and (x>0).all():state='both_broad';a=2
 elif (b<=.4).all():state='both_weak';a=-1
 else:state='mixed';a=-1
 target=r if r>=0 else a;sta='repair' if r>=0 else state;fresh=previous is not None and sta!=previous;previous=sta
 states.append(dict(date=date,state=sta,divergence=state,b5_large=b5[j,0],b5_mid=b5[j,1],b20_large=b[0],b20_mid=b[1],selected=target,raw_divergence=a,price=price))
 for h in [5,12,20]:
  e=j+1;t=e+h
  if t>=len(D):continue
  clocks=[]
  for off in [0,(h+6)//2]:
   if (j-65-off)%(h+6)==0:clocks.append('fixed_'+str(off))
  if fresh and j>=lock.get(h,-1):clocks.append('fresh');lock[h]=j+h+7
  if not clocks:continue
  ret=op[t]/op[e]-1
  for cost,fee in [('normal',.002),('pressure',.004)]:
   for policy,sel in [('divergence',a),('repair',target),('price',price),('same_active_price',p if target>=0 else -1),('same_active_300',0 if target>=0 else -1),('always300',0),('equal',2),('cash',-1)]:
    v=0. if sel<0 else ret.mean()-fee if sel==2 else ret[sel]-fee
    for c in clocks:rows.append(dict(h=h,clock=c,cost=cost,date=date,state=sta,policy=policy,active=sel>=0,net=v,target=sel))
T=pd.DataFrame(rows);T.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);out=[];boots=[];di={d:j for j,d in enumerate(D)}
for (h,c,cost),W in T.groupby(['h','clock','cost']):
 for pe,Q in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  if Q.empty:continue
  V=Q.pivot(index='date',columns='policy',values='net')
  for nm,Z in Q.groupby('policy'):
   a=V[nm]-V.same_active_300;b=V[nm]-V.same_active_price;n=len(a);out.append(dict(h=h,clock=c,cost=cost,period=pe,policy=nm,dates=n,activity=Z.active.mean(),net=Z.net.mean(),alpha300=a.mean(),alpha_price=b.mean(),trim3=np.sort(b)[:-3].mean() if n>3 else np.nan))
  for a,b in [('repair','same_active_price'),('repair','same_active_300'),('divergence','price')]:
   v=(V[a]-V[b]).rename('delta');j=np.array([di[d] for d in v.index]);X=v.groupby(j//60).agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(X),(5000,len(X)));t=X[ix].sum(1);w=t[:,0]/t[:,1];boots.append(dict(h=h,clock=c,cost=cost,period=pe,compare=a+'-'+b,dates=len(v),delta=v.mean(),lo=np.quantile(w,.025) if len(X)>1 else np.nan,hi=np.quantile(w,.975) if len(X)>1 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(T),dates=T.date.nunique(),state_dates=len(states),source_sha=hashlib.sha256((P/'cohort_breadth.csv').read_bytes()).hexdigest()),indent=2));print(S.query("cost=='pressure' and period=='all' and policy in ['divergence','repair','same_active_price','same_active_300','price']").round(5).to_string(index=False),flush=True)

