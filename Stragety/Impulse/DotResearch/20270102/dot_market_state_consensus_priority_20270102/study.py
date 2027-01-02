from pathlib import Path
import json,lzma,hashlib,io,itertools
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_market_state_consensus_priority_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='New causal consensus across two historical market breadth representations (official index membership last observed, strict freshness gate; independent transparent mainboard cap/liquidity size cohorts) and same prior20 ETF price leader. No current membership hindsight. Map large 50/300 to liquid 300, mid to 500; size both_broad is timing not directional vote. Existing source states and known historical daily open total-return price proxy, fixed horizons5/12/20 and same two nonoverlap clocks h+6. Costs 20/40bp. Candidate agreement, majority, strict all, uncertainty half, broad-market confirmation, single-model controls. Compare to same-active same-exposure ETF300, equal300/500 and prior-price leader on identical exits. No live trade, not integer execution.',priority='For exact native covered 2021-01-06 through 2026-08-06, freeze base 60 entry days and 12/3 holding calendar; a sleeve may open next-day only if native already flat at signal close; if future pulse later triggers, sleeve exits next trading open (causal, no ahead-of-signal open assumption). When signal triggers same entry day, exit following open, so one-session portfolio capital conflict remains; no combined account claim. Require exit within exact coverage, independent 2020/late daily proxy without native priority reported separately. Fixed horizon and priority exit are explicitly separate. No ex-post discard of overlap. Selection state known previous close, membership freshness and broad market source at that point. Not a proof of any prospective strategy.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));man=[]
def read(n,f):
 p=D/n/f
 if p.exists():b=p.read_bytes()
 else:
  m=json.loads((p.parent/(f+'.manifest.json')).read_text());chunks=[]
  for v in m['parts']:
   d=(p.parent/v['name']).read_bytes();assert hashlib.sha256(d).hexdigest()==v['sha256'];chunks.append(d)
  b=lzma.decompress(b''.join(chunks));assert hashlib.sha256(b).hexdigest()==m['sha256']
 man.append(dict(source=n,file=f,sha=hashlib.sha256(b).hexdigest(),bytes=len(b)));return pd.read_csv(io.BytesIO(b),dtype={'date':str})
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});cal=sorted(N.date.unique());di={d:j for j,d in enumerate(cal)};codes=['510300','510500'];op=N.pivot(index='date',columns='code',values='market_adj_open').reindex(index=cal,columns=codes).to_numpy();adj=N.pivot(index='date',columns='code',values='market_adj').reindex(index=cal,columns=codes).to_numpy();assert np.isfinite(op).all()
A=read('dot_actual_constituent_breadth_etf_state_20270102','state_daily.csv').set_index('date');S=read('dot_actual_size_cohort_divergence_etf_20270102','states.csv').set_index('date');F=read('dot_actual_constituent_freshness_gate_20270102','freshness_daily.csv');F=F[F.lag==0].set_index('date');B=pd.read_csv(R/'data/daily_breadth.csv');B=B[B.excluded_group==-1].set_index('date');N0=pd.read_csv(R/'data/native_entries.csv');N0=N0[(N0.capital==50000)&(N0.label=='base')].sort_values('date');assert len(N0)==60
active=np.zeros(len(cal),bool);pulses=[]
for x in N0.itertuples():
 j=di[x.date];h=12 if x.mode=='dip' else 3;pulses.append(j);active[j:j+h+1]=True # include exit/reassessment day conservatively
first=di['2021-01-06'];last=di['2026-08-06'];pulses=np.array(pulses)
def weights(x):
 if x==-1:return np.zeros(2)
 if x==2:return np.ones(2)/2
 return np.eye(2)[x]
def idx(c):return 0 if c in ['510050','510300'] else 1 if c=='510500' else -1
out=[];states=[]
for j,date in enumerate(cal):
 if j<65 or date not in S.index or date not in A.index or date not in F.index:continue
 f=bool(F.loc[date,'fresh_all']);m=idx(A.loc[date,'repair']) if f else -1;sz=int(S.loc[date,'selected']);px=int(S.loc[date,'price']);price_rank=int(np.argmax(adj[j]/adj[j-20]-1));agree=(m>=0 and (sz==m or sz==2));strictagree=(m>=0 and sz==m);full_confirm=float(B.loc[date,'b5'])>=.5 and float(B.loc[date,'b20'])>=.6
 votes=[m,sz if sz<2 else -1,px];ct=[votes.count(0),votes.count(1)];major=int(np.argmax(ct)) if max(ct)>=2 else -1
 uncertainty=weights(m) if agree else .5*weights(m) if m>=0 and sz<0 else .5*weights(sz) if sz>=0 and m<0 else .5*np.ones(2)/2 if m>=0 and sz>=0 and m!=sz else np.zeros(2)
 # Strict membership unavailable means abstention, not bearish vote.
 policies={'member':weights(m),'size':weights(sz),'price':weights(px),'agreement':weights(m if agree else -1),'direction_only':weights(m if strictagree else -1),'majority':weights(major),'all_price_agreement':weights(m if agree and px==m else -1),'uncertainty_half':uncertainty,'broad_confirmed':weights(major if full_confirm else -1),'always300':weights(0),'equal':weights(2),'cash':weights(-1)}
 state='both_agree' if agree else 'both_disagree' if m>=0 and sz>=0 else 'one_active' if m>=0 or sz>=0 else 'both_flat'
 states.append(dict(date=date,fresh=f,member=m,size=sz,price=px,price_rank=price_rank,agreement=state,strict_agree=strictagree,majority=major,market_confirm=full_confirm,native_not_flat=bool(active[j]) if first<=j<=last else np.nan))
 for h in [5,12,20]:
  e=j+1;t=e+h
  if t>=len(cal):continue
  clocks=[off for off in [0,(h+6)//2] if (j-65-off)%(h+6)==0]
  if not clocks:continue
  variants=[('unrestricted',t,False)]
  if first<=j and t<=last and not active[j]:
   hits=pulses[(pulses>=e)&(pulses<t)];ex=int(hits[0]+1) if len(hits) else t;assert ex>e or ex==e+1;variants.append(('native_priority',ex,bool(len(hits))))
  for scope,exit,interrupted in variants:
   raw=op[exit]/op[e]-1
   for cost,fee in [('normal',.002),('pressure',.004)]:
    ret=raw-fee
    for off in clocks:
     for p,w in policies.items():
      expo=float(w.sum());net=float(w@ret);same300=float(expo*ret[0]);same_equal=float(expo*ret.mean());sameprice=float(expo*ret[price_rank])
      out.append(dict(date=date,entry=cal[e],exit=cal[exit],h=h,clock=off,cost=cost,scope=scope,policy=p,agreement=state,member_fresh=f,full_confirm=full_confirm,exposure=expo,large=w[0],mid=w[1],net=net,same300=same300,same_equal=same_equal,same_price=sameprice,delta_price=net-sameprice,interrupted=interrupted,holding=exit-e))
Z=pd.DataFrame(out);Z.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);pd.DataFrame(man).to_csv(O/'source_manifest.csv',index=False)
sum0=[];boot=[];family=[]
for key,W in Z.groupby(['h','clock','cost','scope']):
 for pe,T in [('all',W),('2020',W[W.date<'2021-01-06']),('early',W[(W.date>='2021-01-06')&(W.date<'2024-01-01')]),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  if T.empty:continue
  for p,Y in T.groupby('policy'):
   Y=Y.sort_values('date');r=Y.net.to_numpy();a=Y.delta_price.to_numpy();v=np.r_[1,np.cumprod(1+r)];ex=Y.exposure.to_numpy();active0=ex>0
   sum0.append(dict(h=key[0],clock=key[1],cost=key[2],scope=key[3],period=pe,policy=p,dates=len(Y),active=int(active0.sum()),exposure=ex.mean(),net=r.mean(),active_net=float(r[active0].mean()) if active0.any() else np.nan,delta_price=a.mean(),delta_300=(Y.net-Y.same300).mean(),delta_equal=(Y.net-Y.same_equal).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=v[-1]-1,episode_dd=(v/np.maximum.accumulate(v)-1).min(),interruptions=int((Y.interrupted&active0).sum()),mean_hold=Y.loc[active0,'holding'].mean()))
   if len(Y)>=8:
    z=pd.DataFrame(dict(block=Y.date.map(di)//60,delta=a)).groupby('block').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(z),(5000,len(z)));u=z[ix].sum(1);b=u[:,0]/u[:,1];boot.append(dict(h=key[0],clock=key[1],cost=key[2],scope=key[3],period=pe,policy=p,dates=len(Y),lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
  # Correct for comparing multiple consensus arms on same dates versus identical exposure price leader, synchronized date blocks.
  p0=['agreement','direction_only','majority','all_price_agreement','uncertainty_half','broad_confirmed'];V=T[T.policy.isin(p0)].pivot(index='date',columns='policy',values='delta_price').reindex(columns=p0);X=V.to_numpy();n=len(X);blocks=np.array([di[d]//60 for d in V.index]);nb=len(set(blocks))
  if nb>=5:
   mu=X.mean(0);u=np.array([(X[blocks==k]-mu).sum(0) for k in np.unique(blocks)]);se=np.sqrt(nb/(nb-1)*np.sum(u*u,0))/n;obs=np.divide(mu,se,out=np.zeros_like(mu),where=se>1e-12);rng=np.random.default_rng(20270102);sg=np.array(list(itertools.product([-1.,1.],repeat=nb))) if nb<=15 else rng.choice([-1.,1.],size=(10000,nb));b=(sg@u)/n;b=np.divide(b,se,out=np.zeros_like(b),where=se>1e-12);mx=b.max(1);q95=np.quantile(abs(b).max(1),.95)
   for i,p in enumerate(p0):family.append(dict(h=key[0],clock=key[1],cost=key[2],scope=key[3],period=pe,policy=p,dates=n,blocks=nb,mean=mu[i],p_fwer=(1+np.count_nonzero(mx>=obs[i]))/(len(mx)+1),sim_lo=mu[i]-q95*se[i],sim_hi=mu[i]+q95*se[i]))
U=pd.DataFrame(sum0);U.to_csv(O/'summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'block_ci.csv',index=False);F=pd.DataFrame(family);F.to_csv(O/'family_tests.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(Z),dates=Z.date.nunique(),state_days=len(states),native_entries=len(N0),priority_paths=int((Z.scope=='native_priority').sum()),family_tests=len(F),positive_sim_ci=int((F.sim_lo>0).sum())),indent=2))
print(U.query("scope=='native_priority' and cost=='pressure' and period=='all' and h==12")[['clock','policy','dates','active','net','delta_price','trim3','interruptions']].round(5).to_string(index=False));print(F.query("scope=='native_priority' and cost=='pressure' and period=='all'").sort_values('p_fwer').head(10).round(5).to_string(index=False),flush=True)

