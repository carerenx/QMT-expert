from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_constituent_breadth_etf_state_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_audit_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='historical prior-month actual index members from report constituency source/audit; 50/300/500 ETF true adjusted prices. Close decision, next actual open, 5/12/20 holding, no future membership and no current survivor backfill. No real lot fills; proxy screening. Fixed two nonoverlap clocks each horizon and fresh state transitions locked through exit.',rules='price trend: strongest positive prior20 ETF return, otherwise cash; breadth trend: require prior20 positive ETF and internal historical member b20>=60%, b5>=50%, choose strongest internal b20; repair first: if prior5 days internal b5 ever<=20%, current>=50%, ETF5>0, choose greatest breadth improvement, else breadth trend. Relative breadth: if at least one ETF20>0 choose highest b20-benchmark market b20, cash if all negative or b20<50%. Same active ETF300 and same-active price momentum controls; compare constant equal 3 ETF and ETF300; current member hindsight restricted diagnostic for signal flip only. Pressure .4% round cost, normal .2%. No search.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
meta=json.loads((P/'result.json').read_text());B=pd.read_csv(P/'breadth.csv');A=pd.read_csv(U/'daily_breadth_aggregate.csv');A=A[A.excluded_group==-1].set_index('date');D=pd.DatetimeIndex(pd.to_datetime(A.index));ni=['sz50','hs300','zz500'];cc=['510050','510300','510500'];q5=B[B.h==5].pivot(index='date',columns='index',values='breadth').reindex(A.index)[ni].to_numpy();q20=B[B.h==20].pivot(index='date',columns='index',values='breadth').reindex(A.index)[ni].to_numpy();qold=B[B.h==20].pivot(index='date',columns='index',values='current_hindsight').reindex(A.index)[ni].to_numpy();before=pd.DataFrame(q5).shift(1).rolling(5,min_periods=5).min().to_numpy()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=[ns['F'][c].reindex(D) for c in cc];price5=np.array([z.adj.pct_change(5).to_numpy() for z in F]).T;price20=np.array([z.adj.pct_change(20).to_numpy() for z in F]).T;op=np.array([z.adj_open.to_numpy() for z in F]).T;good=np.array([z.usable.to_numpy() for z in F]).T;assert np.isfinite(op).all()
def choose(mask,score):
 ix=np.flatnonzero(mask)
 return int(ix[np.argmax(score[ix])]) if len(ix) else -1
state=[];rows=[];lock={};previous=None
for j,day in enumerate(A.index):
 if j<65 or not np.isfinite(q5[j]).all() or not np.isfinite(q20[j]).all() or not np.isfinite(before[j]).all():continue
 b5=q5[j];b20=q20[j];r5=price5[j];r20=price20[j];ok=good[j];p=choose(ok&(r20>0),r20);eligible=ok&(r20>0)&(b20>=.6)&(b5>=.5);b=choose(eligible,b20);repair=ok&(before[j]<=.2)&(b5>=.5)&(r5>0);r=choose(repair,b5-before[j]);rp=r if r>=0 else b;relative=choose(ok&(r20>0)&(b20>=.5)&(b20>=A.iloc[j].b20),b20);hindsight=choose(ok&(r20>0)&(qold[j]>=.6)&(b5>=.5),qold[j])
 sta='repair' if r>=0 else 'broad_trend' if b>=0 else 'narrow_trend' if p>=0 else 'weak';fresh=previous is not None and sta!=previous;previous=sta
 state.append(dict(date=day,state=sta,momentum=cc[p] if p>=0 else 'cash',breadth=cc[b] if b>=0 else 'cash',repair=cc[rp] if rp>=0 else 'cash',relative=cc[relative] if relative>=0 else 'cash',hindsight=cc[hindsight] if hindsight>=0 else 'cash',b5_50=b5[0],b5_300=b5[1],b5_500=b5[2],b20_50=b20[0],b20_300=b20[1],b20_500=b20[2]))
 for h in [5,12,20]:
  ent=j+1;t=ent+h
  if t>=len(D):continue
  clocks=[]
  for off in [0,(h+6)//2]:
   if (j-65-off)%(h+6)==0:clocks.append('fixed_'+str(off))
  if fresh and j>=lock.get(h,-1):clocks.append('fresh');lock[h]=j+h+7
  if not clocks:continue
  ret=op[t]/op[ent]-1
  for label,fee in [('normal',.002),('pressure',.004)]:
   for pol,sel in [('price',p),('breadth',b),('repair',rp),('relative',relative),('always300',1),('always50',0),('always500',2),('equal3',-2),('cash',-1)]:
    val=0. if sel==-1 else float(ret.mean()-fee) if sel==-2 else float(ret[sel]-fee)
    for c in clocks:rows.append(dict(h=h,clock=c,cost=label,date=day,entry=str(D[ent].date()),exit=str(D[t].date()),state=sta,policy=pol,target='equal3' if sel==-2 else 'cash' if sel==-1 else cc[sel],net=val,active=sel!=-1,matched300=ret[1]-fee if sel!=-1 else 0.,matched_price=ret[p]-fee if sel!=-1 and p>=0 else 0.))
T=pd.DataFrame(rows);T.to_csv(O/'paths.csv',index=False);S=pd.DataFrame(state);S.to_csv(O/'state_daily.csv',index=False);out=[];boots=[];di={d:j for j,d in enumerate(A.index)}
for (h,c,cost),W in T.groupby(['h','clock','cost']):
 for per,Q in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  if Q.empty:continue
  for pol,Z in Q.groupby('policy'):
   v=Z.net.to_numpy();d=v-Z.matched300.to_numpy();a=v-Z.matched_price.to_numpy();eq=np.r_[1,np.cumprod(1+v)];out.append(dict(h=h,clock=c,cost=cost,period=per,policy=pol,dates=len(Z),activity=Z.active.mean(),net=v.mean(),alpha300=d.mean(),alpha_price=a.mean(),trim3=np.sort(a)[:-3].mean() if len(v)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min()))
  V=Q.pivot(index='date',columns='policy',values='net')
  for a in ['breadth','repair','relative']:
   z=V[a]-V.price;j=np.array([di[d] for d in z.index]);b=z.groupby(j//60).agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(b),(5000,len(b)));v=b[ix].sum(1);x=v[:,0]/v[:,1];boots.append(dict(h=h,clock=c,cost=cost,period=per,policy=a,dates=len(z),delta=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,lo=np.quantile(x,.025) if len(b)>1 else np.nan,hi=np.quantile(x,.975) if len(b)>1 else np.nan))
Q=pd.DataFrame(out);Q.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(T),dates=T.date.nunique(),state_dates=len(S),hindsight_signal_disagreement=int((S.breadth!=S.hindsight).sum()),source_sha=meta['matrix_sha']),indent=2));print(Q.query("period=='all' and cost=='pressure' and policy in ['price','breadth','repair','relative','always300']").round(5).to_string(index=False),flush=True)

