from pathlib import Path
import json,lzma,hashlib,itertools,sys
import numpy as np,pandas as pd
R=Path.cwd();O=R/'research/dot_cross_index_etf_creation_confirmation_20270102';O.mkdir(parents=True,exist_ok=True);D=R/'repo/Stragety/Impulse/DotResearch/20270102';SZ=R/'research/dot_szse_etf_share_history_20270102';SS=R/'research/dot_sse_etf_size_history_alt_20270102'
protocol=dict(scope='Fixed pre-registered research script across three panels without adapting rules after seeing primary results: primary 510300/510500 official rounded market scale / actual closing price estimate (validated 126 dates each, 0.0011% max relative error) plus exact SZSE159915; SZSE direct trio 159919/159922/159915; cross-exchange same-index confirmation (300 and500 both issuers, growth single exact). Source 2020-26 available at different starts; never fill missing; compare only actual intersection. Normalize share split at accounting date: 510500 2022-08-26 1.14539, 159922 2022-02-17 1.117385865 and 2024-11-29 2.5 (check ratio vs next day, official cleared data), no 2020+ split 159919/159915. Source shares are listed clearing holdings, net creations/redeems proxy not currency flow or specific investor.',rules='Decision before next open, actual prior close price5/20, share lag1 or lag2 (primary2). Fixed economic bands +/-2% past5 price, +/-0.5% share5, +/-1% share20. Absorption price5 down+positive share5, flight down+negative share5, expansion price5 up+positive share5, distribution up+negative share5; rank by creation or price only as prescribed. Continue/rotation positive price20+share20, mixed policy absorption then continuation, opposite controls. Compare same-active price reversal or trend, actual same date equal and ETF300, ordinary price reversal/momentum; no threshold tuning. Fixed 5/12/20 horizons, two nonoverlap h+6 clocks, 20/40bp cost. Native-priority separate historical exact 60 entry calendar: yesterday flat can open, subsequent actual pulse triggers exit next open, one day conflict possible and not claimed jointly funded. No new trades or integer fill claims.',event='Frozen61 actual original5m reset episodes for gate-only proportional estimated return: if >=2 index share redemptions, halve dip/jump; if >=2 creations, conditional subgroup; no new date outcomes, no exact lot refill claim. Report original baseline by broad/narrow full market; early/late separate. Compare primary & direct and pair on common time support, not independent time replications.',official_splits=['https://www.sse.com.cn/disclosure/fund/announcement/c/new/2022-08-23/510500_20220823_1_aMMa3ZNB.pdf','https://static.cninfo.com.cn/finalpage/2022-02-18/1212394213.PDF','https://www.jsfund.cn/main/a/20241203/483738.shtml'])
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});cal=sorted(N.date.unique());di={d:j for j,d in enumerate(cal)};idxcodes=['510300','510500','159915'];n=len(cal)
def mat(k):return N.pivot(index='date',columns='code',values=k).reindex(index=cal,columns=idxcodes).to_numpy()
op=mat('market_adj_open');px=mat('market_adj');assert np.isfinite(np.c_[op,px]).all();B=pd.read_csv(R/'data/daily_breadth.csv');B=B[B.excluded_group==-1].set_index('date').reindex(cal);N0=pd.read_csv(R/'data/native_entries.csv');N0=N0[(N0.capital==50000)&(N0.label=='base')];active=np.zeros(n,bool);pulses=[]
for a in N0.itertuples():
 j=di[a.date];h=12 if a.mode=='dip' else 3;pulses.append(j);active[j:j+h+1]=True
pulses=np.array(sorted(pulses));first=di['2021-01-06'];last=di['2026-08-06'];src=[];splits=[]
def normalized(p,c,field,actions):
 W=pd.read_csv(p,dtype={'code':str});W=W[W.code==c].set_index('date').reindex(cal);v=W[field].to_numpy(float,copy=True)
 for day,r in actions:
  j=di[day];before=v[j-1];today=v[j];next0=v[j+1];ratio=today/before;ratio_next=next0/today
  assert np.isfinite(ratio) and np.isfinite(ratio_next)
  # Accounting date expected; reject unexplained event, do not choose timing based on returns.
  assert abs(np.log(ratio/r))<.15 and abs(np.log(ratio/r))<abs(np.log(ratio_next/r)),(c,day,r,ratio,ratio_next)
  splits.append(dict(code=c,day=day,ratio_official=r,observed_ratio=ratio,next_ratio=ratio_next,adjusted_residual=ratio/r-1));v[j:]/=r
 src.append(dict(code=c,file=str(p.relative_to(R)),field=field,days=int(np.isfinite(v).sum()),sha=hashlib.sha256(p.read_bytes()).hexdigest(),first=next((d for d,x in zip(cal,v) if np.isfinite(x)),''),last=next((d for d,x in reversed(list(zip(cal,v))) if np.isfinite(x)),'')));return v
g=normalized(SZ/'159915_daily.csv','159915','shares',[]);l=normalized(SS/'estimated_shares.csv','510300','estimated_shares',[]);m=normalized(SS/'estimated_shares.csv','510500','estimated_shares',[('2022-08-26',1.14539)])
trio=np.stack([l,m,g],axis=1);panels={'primary_mix':(trio,None)}
if (SZ/'159919_daily.csv').exists() and (SZ/'159922_daily.csv').exists():
 l2=normalized(SZ/'159919_daily.csv','159919','shares',[]);m2=normalized(SZ/'159922_daily.csv','159922','shares',[('2022-02-17',1.117385865),('2024-11-29',2.5)])
 sz=np.stack([l2,m2,g],axis=1);panels['szse_direct']=(sz,None);panels['paired_confirmation']=(trio,sz)
pd.DataFrame(src).to_csv(O/'source_manifest.csv',index=False);pd.DataFrame(splits).to_csv(O/'split_audit.csv',index=False)
def flow(j,lag,h,a,b):
 t=j-lag;u=np.log(a[t]/a[t-h]);v=np.log(b[t]/b[t-h]) if b is not None else u.copy();return (u+v)/2,u,v
def weights(k):return np.zeros(3) if k<0 else np.eye(3)[k]
def choose(mask,score):return int(np.argmax(np.where(mask,score,-np.inf))) if mask.any() else -1
def signals(j,lag,a,b):
 p=j-1;r5=px[p]/px[p-5]-1;r20=px[p]/px[p-20]-1;f5,u5,v5=flow(j,lag,5,a,b);f20,u20,v20=flow(j,lag,20,a,b)
 if not np.isfinite(np.r_[r5,r20,f5,f20,u5,v5,u20,v20]).all():return None
 pos5=(u5>np.log1p(.005))&(v5>np.log1p(.005));neg5=(u5<np.log1p(-.005))&(v5<np.log1p(-.005));pos20=(u20>np.log1p(.01))&(v20>np.log1p(.01))
 absorb=(r5<-.02)&pos5;flight=(r5<-.02)&neg5;expand=(r5>.02)&pos5;distribute=(r5>.02)&neg5;cont=(r20>0)&pos20;rev=choose(r5<-.02,-r5);mom=choose(r20>0,r20);rv=int(np.argmin(r5));mo=int(np.argmax(r20));p0=choose(absorb,f5);p1=choose(cont,r20)
 arms={'absorption':(p0,rv),'flight_control':(choose(flight,-r5),rv),'expansion':(choose(expand,r20),mo),'distribution_control':(choose(distribute,r20),mo),'continuation':(p1,mo),'flow_rotation':(choose(cont,f20),mo),'state_policy':(p0 if p0>=0 else p1,rv if p0>=0 else mo),'reversal_only':(rev,rv),'momentum_only':(mom,mo),'equal':(3,mo),'cash':(-1,mo)}
 state='absorption' if absorb.any() else 'expansion' if expand.any() else 'flight' if flight.any() else 'distribution' if distribute.any() else 'mixed'
 return dict(state=state,arms=arms,flow5=f5,flow20=f20,pos5=int(pos5.sum()),neg5=int(neg5.sum()),agree3=int(((u5>0)==(v5>0)).sum()),price5=r5,price20=r20)
rows=[];daily=[];events=[];summary=[];boot=[];family=[]
for panel,(a,b) in panels.items():
 for lag in [1,2]:
  prev=None;locks={}
  for j in range(65,n-20):
   z=signals(j,lag,a,b)
   if z is None:continue
   d=cal[j];fresh=prev is not None and z['state']!=prev;prev=z['state'];daily.append(dict(panel=panel,lag=lag,date=d,state=z['state'],pos5=z['pos5'],neg5=z['neg5'],agree3=z['agree3'],flow300=z['flow5'][0],flow500=z['flow5'][1],flowgrowth=z['flow5'][2],flow20_300=z['flow20'][0],flow20_500=z['flow20'][1],flow20_growth=z['flow20'][2]))
   for h in [5,12,20]:
    e=j+1;t=e+h
    if t>=n:continue
    clocks=[str(off) for off in [0,(h+6)//2] if (j-65-off)%(h+6)==0]
    if fresh and j>=locks.get(h,-1):clocks.append('fresh');locks[h]=j+h+7
    if not clocks:continue
    variants=[('unrestricted',t,False)]
    if first<=j and t<=last and not active[j]:
     hit=pulses[(pulses>=e)&(pulses<t)];variants.append(('native_priority',int(hit[0]+1) if len(hit) else t,bool(len(hit))))
    for scope,ex,interrupted in variants:
     for cost,fee in [('normal',.002),('pressure',.004)]:
      r=op[ex]/op[e]-1-fee
      for c0 in clocks:
       for name,(k,kbase) in z['arms'].items():
        w=np.ones(3)/3 if k==3 else weights(k);expo=w.sum();net=float(w@r);same=float(expo*r[kbase]);rows.append(dict(panel=panel,lag=lag,date=d,entry=cal[e],exit=cal[ex],h=h,clock=c0,cost=cost,scope=scope,arm=name,state=z['state'],active=bool(expo),target='equal' if k==3 else idxcodes[k] if k>=0 else 'cash',net=net,same_price=same,delta=net-same,same300=float(expo*r[0]),same_equal=float(expo*r.mean()),interrupted=interrupted,pos5=z['pos5'],neg5=z['neg5']))
 # Actual original 5m episodes same dates, no synthetic share budget calculation.
 E0=[]
 for co,fn in [('2020','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv'),('late','dot_native_late_true_5m_rounds_20270102/summary.csv')]:
  W=pd.read_csv(D/fn);W['cohort']=co;E0.append(W[['date','mode','capital','scenario','ret','marked_dd','settled','cohort']])
 E=pd.concat(E0,ignore_index=True);assert E.settled.all() and E.date.nunique()==61
 for x in E.itertuples():
  j=di[x.date]
  for lag in [1,2]:
   z=signals(j,lag,a,b)
   if z is None:continue
   red=z['neg5']>=2;create=z['pos5']>=2;prior_b5=float(B.loc[cal[j-1],'b5']);events.append(dict(panel=panel,lag=lag,date=x.date,mode=x.mode,capital=x.capital,scenario=x.scenario,cohort=x.cohort,base=x.ret,dd=x.marked_dd,broad=prior_b5<=.2,redemption=red,creation=create,state=z['state'],flow300=z['flow5'][0],flow500=z['flow5'][1],flowgrowth=z['flow5'][2],half_redemption=x.ret*.5 if red else x.ret,only_creation=x.ret if create else 0.,half_no_creation=x.ret if create else x.ret*.5))
Z=pd.DataFrame(rows);Z.to_csv(O/'paths.csv',index=False);pd.DataFrame(daily).to_csv(O/'daily_states.csv',index=False);J=pd.DataFrame(events);J.to_csv(O/'pulse_paired.csv',index=False)
for key,W in Z.groupby(['panel','lag','h','clock','cost','scope']):
 for per,T in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  if T.empty:continue
  for p,Y in T.groupby('arm'):
   Y=Y.sort_values('date');q=Y.delta.to_numpy();r=Y.net.to_numpy();v=np.r_[1,np.cumprod(1+r)];summary.append(dict(panel=key[0],lag=key[1],h=key[2],clock=key[3],cost=key[4],scope=key[5],period=per,arm=p,dates=len(Y),active=int(Y.active.sum()),net=r.mean(),active_net=Y[Y.active].net.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,delta300=(Y.net-Y.same300).mean(),delta_equal=(Y.net-Y.same_equal).mean(),compound=v[-1]-1,endpoint_dd=float((v/np.maximum.accumulate(v)-1).min()),interruptions=int((Y.active&Y.interrupted).sum())))
   if len(Y)>=8:
    g=pd.DataFrame(dict(block=Y.date.map(di)//60,delta=q)).groupby('block').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(g),(5000,len(g)));a0=g[ix].sum(1);b0=a0[:,0]/a0[:,1];boot.append(dict(panel=key[0],lag=key[1],h=key[2],clock=key[3],cost=key[4],scope=key[5],period=per,arm=p,dates=len(Y),lo=np.quantile(b0,.025),hi=np.quantile(b0,.975)))
  arms=['absorption','flight_control','expansion','distribution_control','continuation','flow_rotation','state_policy'];V=T[T.arm.isin(arms)].pivot(index='date',columns='arm',values='delta').reindex(columns=arms);x=V.to_numpy();dates=V.index.tolist();g=np.array([di[d]//60 for d in dates]);nb=len(set(g))
  if nb>=5:
   mu=x.mean(0);u=np.array([(x[g==b]-mu).sum(0) for b in np.unique(g)]);se=np.sqrt(nb/(nb-1)*np.sum(u*u,0))/len(x);obs=np.divide(mu,se,out=np.zeros_like(mu),where=se>1e-12);rng=np.random.default_rng(20270102);sg=np.array(list(itertools.product([-1.,1.],repeat=nb))) if nb<=15 else rng.choice([-1.,1.],size=(10000,nb));t=(sg@u)/len(x);t=np.divide(t,se,out=np.zeros_like(t),where=se>1e-12);mx=t.max(1);q95=np.quantile(abs(t).max(1),.95)
   for i,p in enumerate(arms):family.append(dict(panel=key[0],lag=key[1],h=key[2],clock=key[3],cost=key[4],scope=key[5],period=per,arm=p,dates=len(V),blocks=nb,mean=mu[i],p_fwer=(1+np.count_nonzero(mx>=obs[i]))/(1+len(mx)),sim_lo=mu[i]-q95*se[i],sim_hi=mu[i]+q95*se[i]))
U=pd.DataFrame(summary);U.to_csv(O/'summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'block_ci.csv',index=False);F=pd.DataFrame(family);F.to_csv(O/'family_tests.csv',index=False)
out=[]
for key,W in J.groupby(['panel','lag','mode','capital','scenario']):
 for per,Y in [('all',W)]+[(p,W[W.cohort==p]) for p in W.cohort.unique()]:
  for label,V in [('all',Y),('creation',Y[Y.creation]),('redemption',Y[Y.redemption]),('neutral',Y[~Y.creation&~Y.redemption]),('broad',Y[Y.broad]),('narrow',Y[~Y.broad])]:
   if V.empty:continue
   for a in ['half_redemption','only_creation','half_no_creation']:
    q=(V[a]-V.base).to_numpy();out.append(dict(panel=key[0],lag=key[1],mode=key[2],capital=key[3],scenario=key[4],period=per,state=label,policy=a,dates=len(V),base=V.base.mean(),candidate=V[a].mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,dd=V.dd.mean(),redemption=int(V.redemption.sum()),creation=int(V.creation.sum())))
PD=pd.DataFrame(out);PD.to_csv(O/'pulse_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(panels=list(panels),daily_state_rows=len(daily),paths=len(Z),pulse_paths=len(J),pulse_dates=J.groupby('panel').date.nunique().to_dict(),family_tests=len(F),positive_sim_ci=int((F.sim_lo>0).sum())),indent=2))
print(U.query("period=='all' and lag==2 and cost=='pressure' and h==12 and scope=='unrestricted' and clock!='fresh'")[['panel','clock','arm','dates','active','net','delta','trim3']].round(5).to_string(index=False));print(PD.query("capital==50000 and scenario=='joint' and period=='all' and state=='all' and lag==2").round(5).to_string(index=False),flush=True)

