from pathlib import Path
import json,hashlib,itertools
import numpy as np,pandas as pd
R=Path.cwd();P=R/'research/dot_sector_etf_actual_daily_source_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_sector_etf_local_shock_state_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='2020-26 actual six named industry ETF raw daily source with issuer action reconciliation, 3 actual halt dates preserved. Fixed six and two predeclared disjoint three-sector baskets A brokers/chips/medical, B defense/liquor/banks, same dates not independent. Decision at close t, actual next open to actual next-open exit 5/12/20 days, 20/40bp cost, two nonoverlapping h+6 clocks, no threshold tuning. State definitions: broad dip b5<=20% and HS300 past5<-2%; broad rise b20>=60% and HS300 trend20>0; local shock b5>20%, sector past5<-4% and relative to HS300<-3%; repair confirmation sees yesterday local shock and today sector close return>0, market not broad dip; leadership dispersion if fixed 6/3 basket past5 cross-sectional std above prior120 80th percentile (no current), b20>=40%, sector20 relative>=3%. Candidate weakest local shock, weakest repaired relative, strongest relative20 leadership, broad dip weakest/broad rise strongest and opposite controls, adaptive local repair then leadership, simple unconditional momentum/reversal, equal sector, HS300. Same active exposure vs equal, exact relative comparisons, no actual future data used at selection. Corporate actions in actual gross holding via exact split units and cash distribution, no dividend reinvest. No future volume eligibility; use prior20 median traded amount >=1e8. Missing entry/exit quote after selection marked unresolved and common fixed calendar exclusions disclosed; official known split halt days posted, no imputed trade; if hold crosses halt but both execution prices exist, actual per-share split and cash. Normal/stress fractional daily price proxy, separate extreme high-buy/low-sell stress; no integer order or actual minute execution. Native-priority proxy only from known close cash; future new pulse exits next open, one session conflict possible, no capital merger. Market states not promised alpha.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));Q=pd.read_csv(P/'adjusted_daily.csv',dtype={'code':str});N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});cal=sorted(N.date.unique());di={d:i for i,d in enumerate(cal)};codes=['512000','512480','512170','512660','512690','512800','510300'];n=len(cal);C={c:i for i,c in enumerate(codes)};sets={'six':np.arange(6),'A':np.array([0,1,2]),'B':np.array([3,4,5])}
# raw 510300 previous validated source only for economic comparison, not extreme intraday range.
N=N[N.code=='510300'].set_index('date').reindex(cal);N0=pd.DataFrame({'code':'510300','date':cal,'open':N.raw_close.to_numpy()*N.market_adj_open.to_numpy()/N.market_adj.to_numpy(),'close':N.raw_close.to_numpy(),'signal_index':N.market_adj.to_numpy(),'split':N.market_split.to_numpy(),'cash':N.cash.to_numpy(),'amount':np.inf})
Q=pd.concat([Q,N0],ignore_index=True)
def mat(k):
 return Q.pivot(index='date',columns='code',values=k).reindex(index=cal,columns=codes).to_numpy()
op=mat('open');px=mat('signal_index');hi=mat('high');lo=mat('low');sp=mat('split');cash=mat('cash');amount=mat('amount');breadth=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal)
# Split cash paid during hold even if declared before sale; exact gross entitlement, cash receivable is not sold early.
def returns(e,t,stress=False):
 out=np.full(7,np.nan)
 for k in range(7):
  if not np.isfinite(op[e,k]) or not np.isfinite(op[t,k]):continue
  buy=hi[e,k] if stress and k<6 else op[e,k];sell=lo[t,k] if stress and k<6 else op[t,k];qty=1.;money=0.
  for j in range(e+1,t+1):
   if np.isfinite(cash[j,k]):money+=qty*cash[j,k]
   if np.isfinite(sp[j,k]):qty*=sp[j,k]
  out[k]=(qty*sell+money)/buy-1
 # Verified adjusted open ratio for 300 as total return proxy, avoids raw reference inconsistency.
 if np.isfinite(N.market_adj_open.iloc[e]) and np.isfinite(N.market_adj_open.iloc[t]):out[6]=N.market_adj_open.iloc[t]/N.market_adj_open.iloc[e]-1
 return out
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'");active=np.zeros(n,bool);pulses=[]
for z in E.itertuples():
 j=di[z.start];h=min(12 if z.mode=='dip' else 3,di[z.last]-j+1);active[j:j+h]=True;pulses.append(j)
pulses=np.array(sorted(pulses));first=di['2021-01-06'];last=di['2026-08-06'];rows=[];states=[];unresolved=[];eliglog=[]
# State exposures per fixed basket use all dates satisfying decision history, no future outcome.
for group,kset in sets.items():
 r5=np.full((n,7),np.nan);r20=r5.copy();r1=r5.copy()
 for h,arr in [(1,r1),(5,r5),(20,r20)]:
  for j in range(h,n):
   if np.isfinite(px[j-h:j+1]).all(0).any():
    valid=np.isfinite(px[j-h:j+1]).all(0);arr[j,valid]=px[j,valid]/px[j-h,valid]-1
 disp=np.array([np.std(r[kset]) if np.isfinite(r[kset]).all() else np.nan for r in r5]);priorhi=pd.Series(disp).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy()
 for j in range(125,n-21):
  if not np.isfinite(np.r_[r5[j,kset],r20[j,kset],r1[j,kset],r5[j,6],r20[j,6],r5[j-1,kset],r5[j-1,6],priorhi[j],breadth.iloc[j].b5,breadth.iloc[j].b20,breadth.iloc[j-1].b5]).all():continue
  liq=np.all(np.isfinite(amount[j-19:j+1,kset]),axis=0)&(np.median(amount[j-19:j+1,kset],axis=0)>=1e8)
  if not liq.all():eliglog.append(dict(group=group,date=cal[j],reason='at least one prior liquidity/quote incomplete'));continue
  b5=float(breadth.iloc[j].b5);b20=float(breadth.iloc[j].b20);rel5=r5[j,kset]-r5[j,6];rel20=r20[j,kset]-r20[j,6];yrel5=r5[j-1,kset]-r5[j-1,6]
  broad_dip=b5<=.2 and r5[j,6]<-.02;broad_rise=b20>=.6 and r20[j,6]>0;local=(b5>.2)&(r5[j,kset]<-.04)&(rel5<-.03);repair=(breadth.iloc[j-1].b5>.2)&(r5[j-1,kset]<-.04)&(yrel5<-.03)&(r1[j,kset]>0)&(not broad_dip);lead=(disp[j]>=priorhi[j])&(b20>=.4)&(rel20>=.03)
  def choose(mask,score):return int(kset[np.argmax(np.where(mask,score,-np.inf))]) if np.any(mask) else -1
  w0=int(kset[np.argmin(rel5)]);m0=int(kset[np.argmax(rel20)]);best_repair=choose(repair,-yrel5);best_lead=choose(lead,rel20)
  arms={'local_reversal':choose(local,-rel5),'local_continuation':choose(local,rel5),'confirmed_repair':best_repair,'leadership':best_lead,'leader_fade':w0 if lead.any() else -1,'broad_dip_reversal':w0 if broad_dip else -1,'broad_dip_quality':m0 if broad_dip else -1,'broad_rise_momentum':m0 if broad_rise else -1,'state_policy':best_repair if best_repair>=0 else best_lead,'momentum':m0,'reversal':w0,'equal':7,'ha300':6,'cash':-1}
  state='broad_dip' if broad_dip else 'local_repair' if repair.any() else 'local_shock' if local.any() else 'leadership' if lead.any() else 'broad_rise' if broad_rise else 'quiet'
  states.append(dict(group=group,date=cal[j],state=state,b5=b5,b20=b20,local=int(local.sum()),repair=int(repair.sum()),lead=int(lead.sum()),disp=disp[j],priorhi=priorhi[j]))
  for h in (5,12,20):
   e=j+1;t=e+h
   for clock in (0,(h+6)//2):
    if (j-125-clock)%(h+6):continue
    scopes=[('unrestricted',t)]
    if first<=j and t<=last and not active[j]:
     hit=pulses[(pulses>=e)&(pulses<t)];scopes.append(('native_priority',int(hit[0])+1 if len(hit) else t))
    for scope,ex in scopes:
     ret=returns(e,ex);stress=returns(e,ex,True)
     if not np.isfinite(ret[np.r_[kset,6]]).all():
      unresolved.append(dict(group=group,date=cal[j],entry=cal[e],exit=cal[ex],h=h,clock=clock,scope=scope,missing=[codes[k] for k in np.r_[kset,6] if not np.isfinite(ret[k])]))
      continue
     for cost,fee in [('normal',.002),('pressure',.004),('daily_adverse',.004)]:
      z=stress if cost=='daily_adverse' else ret;sector_equal=z[kset].mean()-fee;broad=z[6]-fee
      for arm,k in arms.items():
       exposure=float(k>=0);net=0. if k<0 else sector_equal if k==7 else z[k]-fee
       rows.append(dict(group=group,date=cal[j],entry=cal[e],exit=cal[ex],h=h,clock=clock,scope=scope,cost=cost,arm=arm,state=state,active=bool(exposure),target='equal_sector' if k==7 else codes[k] if k>=0 else 'cash',net=net,equal_sector=sector_equal*exposure,broad=broad*exposure,delta=net-sector_equal*exposure,delta_broad=net-broad*exposure,interrupted=ex!=t))
J=pd.DataFrame(rows);J.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'daily_states.csv',index=False);pd.DataFrame(unresolved).to_csv(O/'unresolved.csv',index=False);pd.DataFrame(eliglog).to_csv(O/'decision_ineligible.csv',index=False)
out=[];ci=[];family=[];arms0=['local_reversal','local_continuation','confirmed_repair','leadership','leader_fade','broad_dip_reversal','broad_dip_quality','broad_rise_momentum','state_policy']
for key,T in J.groupby(['group','h','clock','scope','cost']):
 for period,W in [('all',T),('early',T[T.date<'2024-01-01']),('recent',T[(T.date>='2024-01-01')&(T.date<='2026-08-06')]),('late',T[T.date>'2026-08-06'])]:
  if W.empty:continue
  for arm,Y in W.groupby('arm'):
   q=Y.delta.to_numpy();r=Y.net.to_numpy();z=np.r_[1,np.cumprod(1+r)]
   out.append(dict(group=key[0],h=key[1],clock=key[2],scope=key[3],cost=key[4],period=period,arm=arm,dates=len(Y),active=Y.active.sum(),net=r.mean(),active_mean=Y[Y.active].net.mean(),delta=q.mean(),delta_broad=Y.delta_broad.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,compound=z[-1]-1,endpoint_dd=(z/np.maximum.accumulate(z)-1).min(),interrupted=int((Y.active&Y.interrupted).sum())))
  U=W[W.arm.isin(arms0)].pivot(index='date',columns='arm',values='delta').reindex(columns=arms0);x=U.to_numpy();assert np.isfinite(x).all();g=np.array([di[d]//60 for d in U.index]);nb=len(set(g))
  if nb>=5:
   mu=x.mean(0);a=np.array([(x[g==b]-mu).sum(0) for b in np.unique(g)]);se=np.sqrt(nb/(nb-1)*(a*a).sum(0))/len(x);r=np.random.default_rng(20270102);sg=np.array(list(itertools.product([-1.,1.],repeat=nb))) if nb<=12 else r.choice([-1.,1.],size=(10000,nb));z=(sg@a)/len(x);z=np.divide(z,se,out=np.zeros_like(z),where=se>1e-12);crit=np.quantile(np.abs(z).max(1),.95)
   for k,arm in enumerate(arms0):family.append(dict(group=key[0],h=key[1],clock=key[2],scope=key[3],cost=key[4],period=period,arm=arm,dates=len(U),mean=mu[k],sim_lo=mu[k]-crit*se[k],sim_hi=mu[k]+crit*se[k],blocks=nb))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);F=pd.DataFrame(family);F.to_csv(O/'family_tests.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(J),daily_states=len(states),unresolved=len(unresolved),decision_ineligible=len(eliglog),family_tests=len(F),positive_sim_ci=int((F.sim_lo>0).sum())),indent=2));print(S.query("group=='six' and scope=='unrestricted' and cost=='pressure' and h==12 and period=='all'")[['clock','arm','dates','active','net','delta','trim3','delta_broad']].round(5).to_string(index=False),flush=True)

