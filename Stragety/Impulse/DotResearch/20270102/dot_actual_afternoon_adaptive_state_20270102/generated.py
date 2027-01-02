from pathlib import Path
import pandas as pd,numpy as np,hashlib,json,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_afternoon_adaptive_state_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_afternoon_state_native_source_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='new afternoon 14:00 decision market state. Original105 fixed historical coverage, split by stable SHA into five disjoint groups; peer breadth of other four groups only. 2020-26 old actual1m aggregate5m and late99 independently obtained true5m, no synthetic minutes. ETF actual 10am and 14pm, percentages vs official adjusted reference. Same eligible peers at both clocks (actual valid regular source, non-ST, both quotes).',states='repair: ETF10<=-1%, ETF14/ETF10-1>=.75%, peer breadth10<=35%,14>=55%. Afternoon breakout: ETF10 within +/-0.5%, 14/10 gain>=1%, peer breadth14>=65%. Fade: ETF10>=+1%, afternoon decline<=-.75%, breadth10>=65%,14<=45%. Persistent down: ETF10<=-1%, afternoon nonpositive and breadth14<=35%. No state today/fixed diagnostic control every 13d. Fresh state episodes only, h1/3/5 lock through exit+3, no same-day sell.',selection='after 14:00 completed bar, each target pool5 seats by intraday 10→14 standardized return (repair strength), prior20 momentum (breakout), lowvol/highvol/laggard/ETF contrasts. Fade/down cash policy (test lowvol/highvol as diagnostic not short). Actual 14:10 bar high buy if <= prior14:05 close*1.01 and actual ref upper 9.5%; actual future low sell if >= prior close*.99 and actual ref lower guard (5% ST), retry upto3 days. Daily adjusted gross return chain, .6/1% stock friction, .2/.4% ETF, equal fractional seat proxy not actual integer fills; missing entry cash, unsold actual mark and reported. Separate strict settled cohorts, calendar date/block, late99 prospective historical source.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
A=np.load(P/'actual_afternoon_safe.npz',allow_pickle=False);D=A['dates'].tolist();C=A['codes'].tolist();bars=A['bars'];price=A['price'];ref=A['reference'];active=A['active'];st=A['st'];quality=A['quality'];n=len(D);assert A['times'].tolist()==[600,840,845,850]
B=np.load(U/'official_daily_safe.npz');ci={c:k for k,c in enumerate(B['codes'])};cols=np.array([ci[('sh.' if c.startswith('6') else 'sz.')+c] for c in C[1:]])
amt=np.c_[np.full(n,np.nan),B['amount'][:,cols]];good=active&np.isfinite(price)&(price>0)&np.isfinite(ref)&(ref>0);flat=(~active)&np.isfinite(price)&(price>0)&np.isfinite(ref)&(ref>0)&(abs(price/ref-1)<1e-7);lr=np.where(good,np.log(price/ref),np.where(flat,0.,np.nan));seg=np.cumsum(~np.isfinite(lr),axis=0,dtype=np.int16);adj=np.exp(np.cumsum(np.where(np.isfinite(lr),lr,0.),axis=0));vol=pd.DataFrame(lr).rolling(20,min_periods=20).std().shift(1).to_numpy();r20=pd.DataFrame(lr).rolling(20,min_periods=20).sum().shift(1).to_numpy();liq=pd.DataFrame(np.where(good,amt,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy();groups=np.array([-1]+[int.from_bytes(hashlib.sha256(('after1400/'+c).encode()).digest()[:8],'little')%5 for c in C[1:]]);assert len(groups)==106
p10=bars[:,0,:,3];p14=bars[:,1,:,3];intra=p14/p10-1;rel10=p10/ref;rel14=p14/ref;quote=np.isfinite(p10)&np.isfinite(p14)&(p10>0)&(p14>0)&(bars[:,0,:,4]>0)&(bars[:,1,:,4]>0)&quality
def order_valid(j,k,side):
 if not active[j,k] or not quality[j,k] or side>0 and st[j,k] or not np.isfinite(ref[j,k]) or ref[j,k]<=0:return (False,np.nan)
 p,b=bars[j,2,k],bars[j,3,k]
 for z in [p,b]:
  if not np.isfinite(z).all() or z[4]<=0 or z[5]/z[4]<z[2]-.011 or z[5]/z[4]>z[1]+.011:return (False,np.nan)
 if side>0:
  raw=float(b[1]);lim=min(p[3]*1.01,ref[j,k]*1.095)
  return (bool(raw<=lim+1e-8),raw)
 raw=float(b[2]);lim=max(p[3]*.99,ref[j,k]*(.955 if st[j,k] else .905));return (bool(raw>=lim-1e-8),raw)
buyok=np.zeros((n,len(C)),bool);sellok=buyok.copy();bp=np.full((n,len(C)),np.nan);sp=bp.copy()
for j in range(n):
 for k in range(len(C)):
  v,x=order_valid(j,k,1);buyok[j,k]=v;bp[j,k]=adj[j,k]*x/price[j,k] if v else np.nan
  v,x=order_valid(j,k,-1);sellok[j,k]=v;sp[j,k]=adj[j,k]*x/price[j,k] if v else np.nan
m0=pd.Series(rel10[:,0]-1).shift(1).rolling(252,min_periods=126);a0=pd.Series(intra[:,0]).shift(1).rolling(252,min_periods=126);mlo=m0.quantile(.2).to_numpy();mhi=m0.quantile(.8).to_numpy();alo=a0.quantile(.2).to_numpy();ahi=a0.quantile(.8).to_numpy()
rows=[];states=[];prior={};lock={};picks=[]
for j in range(65,n-8):
 if not quote[j,0] or not np.isfinite([mlo[j],mhi[j],alo[j],ahi[j]]).all():continue
 etf10=rel10[j,0]-1;after=intra[j,0]
 for g in range(5):
  peer=quote[j]&(groups>=0)&(groups!=g)&(~st[j]);nt=int(peer.sum())
  if nt<50:continue
  b10=(rel10[j,peer]>1).mean();b14=(rel14[j,peer]>1).mean()
  sta='repair' if etf10<=mlo[j] and after>=max(0.,ahi[j]) and b14-b10>=.20 and b14>=.5 else 'breakout' if etf10>mlo[j] and after>=max(0.,ahi[j]) and b14>=.60 else 'fade' if etf10>=mhi[j] and after<=min(0.,alo[j]) and b10-b14>=.20 and b14<=.5 else 'persistent_down' if etf10<=mlo[j] and after<=0 and b14<=.35 else 'none'
  fresh=g in prior and prior[g]!=sta;prior[g]=sta;states.append(dict(date=D[j],group=g,state=sta,b10=b10,b14=b14,etf10=etf10,after=after,peer=nt))
  if sta=='none' and j%13==0:sta='control';fresh=True
  if not fresh or sta=='none':continue
  ix=np.flatnonzero(quote[j]&(groups==g)&(~st[j])&(p14[j]>3)&(p14[j]<90)&(liq[j]>=1e8)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r20[j]))
  if len(ix)<5:continue
  score=intra[j]/np.maximum(vol[j],1e-9)
  def select(x,k):return np.array(sorted(ix,key=lambda i:(k*x[i],C[i]))[:5])
  arms=dict(strength=select(score,-1),laggard=select(score,1),momentum=select(r20[j],-1),lowvol=select(vol[j],1),highvol=select(vol[j],-1))
  for a,v in arms.items():picks.append(dict(date=D[j],group=g,state=sta,arm=a,picks=' '.join(C[k] for k in v),eligible=len(ix)))
  for h in [1,3,5]:
   if j<lock.get((g,h),-1):continue
   lock[g,h]=j+h+4;end=j+h;last=end+3
   f=buyok[j];sold=np.zeros(len(C),bool);px=np.full(len(C),np.nan);sg=seg[j]
   for k in range(end,last+1):
    v=f&~sold&sellok[k]&(seg[k]==sg);px[v]=sp[k,v];sold[v]=True
   for k in range(last,j-1,-1):
    v=f&~sold&np.isnan(px)&np.isfinite(adj[k])&(seg[k]==sg)&np.isfinite(price[k])&(price[k]>0);px[v]=adj[k,v]
   rr=np.zeros(len(C));rr[f]=px[f]/bp[j,f]-1;assert np.isfinite(rr).all()
   for cost,fee in [('normal',.006),('pressure',.010)]:
    val={a:float((rr[v]-fee*f[v]).mean()) for a,v in arms.items()};val['etf']=float(rr[0]-(.002 if cost=='normal' else .004)*f[0]);val['cash']=0.
    selected='strength' if sta=='repair' else 'momentum' if sta=='breakout' else 'cash';val['policy']=val[selected]
    for a,r in val.items():
     v=arms[a] if a in arms else arms[selected] if a=='policy' and selected in arms else np.array([0]) if a=='etf' else np.array([],dtype=int)
     rows.append(dict(date=D[j],group=g,state=sta,h=h,cost=cost,arm=a,net=r,planned=len(v),filled=int(f[v].sum()),settled=int(sold[v].sum()),valid=bool((~f[v]|sold[v]).all())))
 if j%300==0:print('afternoon states',j,len(rows),flush=True)
T=pd.DataFrame(rows);T.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);pd.DataFrame(picks).to_csv(O/'picks_local.csv',index=False);out=[];boots=[]
for (h,cost),W in T.groupby(['h','cost']):
 for state,X in W.groupby('state'):
  for pe,Q in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
   if Q.empty:continue
   K=['date','group'];V=Q.pivot(index=K,columns='arm',values='net');A0=Q.pivot(index=K,columns='arm',values='valid');V=V[A0.all(axis=1)];Z=V.groupby('date').mean();n0=len(Z)
   if not n0:continue
   for a in Z:
    z=Z[a]-Z.etf;out.append(dict(h=h,cost=cost,state=state,period=pe,arm=a,dates=n0,groups=len(V),net=Z[a].mean(),etf=Z.etf.mean(),alpha=z.mean(),trim3=np.sort(z)[:-3].mean() if n0>3 else np.nan))
   for a,b in [('strength','laggard'),('strength','lowvol'),('momentum','lowvol'),('policy','etf')]:
    v=Z[a]-Z[b];j0=np.array([D.index(x) for x in v.index]);q=v.groupby(j0//60).agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(q),(5000,len(q)));t=q[ix].sum(1);w=t[:,0]/t[:,1];boots.append(dict(h=h,cost=cost,state=state,period=pe,comparison=a+'-'+b,dates=n0,delta=v.mean(),lo=np.quantile(w,.025) if len(q)>1 else np.nan,hi=np.quantile(w,.975) if len(q)>1 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(T),dates=T.date.nunique(),state_rows=len(states),state_counts=pd.DataFrame(states).state.value_counts().to_dict(),source_sha=hashlib.sha256((P/'actual_afternoon_safe.npz').read_bytes()).hexdigest()),indent=2));print(S.query("h==3 and cost=='pressure' and period in ['all','late'] and arm in ['policy','strength','momentum','lowvol','etf']").round(5).to_string(index=False),flush=True)

