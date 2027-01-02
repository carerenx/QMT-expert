from pathlib import Path
import json,hashlib,math
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_segregated_defensive_reserve_20270102';O=R/'research/dot_defensive_reserve_true_5m_event_transfer_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Original true 5-minute settled independent reset events frozen previously: 2020 extra16, old41, late4; compare original 50k vs 30k+20k separate reserve actual daily ETF proxy of two predeclared baskets, static cash/bond/gold/equal. Two timing diagnostics: reset reserve at event date open (only hypothetical independent state window, not trade signal known before open), and static reserve bought 2020-01-06 and held, proportional 20k mark change over observed pulse window (not integer reset). Fixed normal vs joint pressure, same event horizon max native days across 3/5w; already settled early native stays cash. Real actual integer reset reserve and all fee/price bounds inherited 284; optional liquidation at final close normal or low pressure, fee included. 5-minute maximum DD not whole minute. For reset combined DD conservative necessary range from native 5m markedDD and reserve low/high envelopes; available late actual daily native marks for tighter bound if source dates match. No compounding independently reset/overlapping events, use same-date paired effect, 60-trading-day block bootstrap and trim3, 2020/old/late separately. Actual future untouched test not claimed.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
orig=(P/'study.py').read_text();body=orig[orig.index('Q=pd.read_csv'):orig.index(' p3=EP[30000];p5=EP[50000];before=')];body=body.replace("Q=pd.read_csv(O/'defensive_daily.csv'","Q=pd.read_csv(P/'defensive_daily.csv'")
# remove existing fixed 1353 episode check, unrelated to event resetting.
a=body.index('E=pd.read_csv');b=body.index('def fee');body=body[:a]+body[b:];exec(body)
P=R/'research/dot_segregated_defensive_reserve_20270102';arms=['cash','bond','gold','naive_equal'];start=di['2020-01-06'];end=di['2026-12-31'];cont={};out=[];events=[];rets=[];ledger=[]
for basket,ix in baskets:
 for arm in arms:
  for cost in ['normal','pressure']:
   sim(basket,ix,arm,0,cost);W=daily[-1].set_index('date');cont[basket,arm,cost]=W
# Event execution uses changed windows, unchanged static sizing/calibration.
E=[]
for cohort,fn in [('2020','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv'),('late','dot_native_late_true_5m_rounds_20270102/summary.csv')]:
 T=pd.read_csv(D/fn);T['cohort']=cohort;E.append(T)
E=pd.concat(E,ignore_index=True);assert E.date.nunique()==61 and E.settled.all() and E.all_held_5m_marked.all()
late=pd.read_csv(D/'dot_native_late_true_5m_rounds_20270102/daily_local.csv')
for key,T in E.groupby(['date','mode','cohort','scenario']):
 d,mode,cohort,sc=key;W=T.set_index('capital');a=W.loc[30000];b=W.loc[50000];start=di[d];end=start+int(max(a.days,b.days))-1;last=cal[end];assert last<=cal[-1];native3=30000*(1+a.ret);native5=50000*(1+b.ret);cost='normal' if sc=='normal' else 'pressure';dc=1+a.marked_dd;assert dc>0
 for basket,ix in baskets:
  for arm in arms:
   o0=len(orders);a0=len(actlog);sim(basket,ix,arm,0,cost);Z=daily[-1].copy();assert len(Z)==end-start+1;z=Z.iloc[-1];px=cl[end,ix] if cost=='normal' else lo[end,ix];qt=np.array([z.shares_bond,z.shares_gold],dtype=np.int64);sale=0.
   if len(Z)>1:
    for l,q in enumerate(qt):
     if q>0:sale+=q*px[l]-fee(q*px[l],.0005 if cost=='normal' else .0015)
   liquid=z.cash+z.due+sale;reserve=z.nav;nav=native3+reserve;liquid_nav=native3+liquid
   hold=cont[basket,arm,cost];ratio=hold.loc[last].nav/hold.loc[cal[start-1]].nav;cont_nav=native3+20000*ratio
   # conservative 5m drawdown lower/upper bounds using one entire native reset round.
   lo_n=30000*dc;hi_n=native3/dc;assert lo_n<=native3+1e-6 and hi_n>=30000-1e-6
   combine_low=lo_n+Z.low_envelope.min();combine_high=hi_n+Z.high_envelope.max();bounds=min(combine_low,50000,nav)/max(combine_high,50000,nav)-1
   # Late exact day-mark bound, with daily stock marks and actual 5m episode DD.
   daily_dd=np.nan;late_bound=np.nan
   if cohort=='late':
    L=late[(late.date==d)&(late.capital==30000)&(late.scenario==sc)].set_index('day').reindex(Z.date)
    v=L.nav.ffill().fillna(30000).to_numpy();assert abs(v[-1]-native3)<1e-5
    vr=Z.nav.to_numpy();V=np.r_[50000,v+vr];daily_dd=(V/np.maximum.accumulate(V)-1).min()
    ll=np.r_[30000,np.maximum.accumulate(np.r_[30000,v[:-1]])*dc];uu=np.r_[30000,np.minimum.accumulate(v[::-1])[::-1]/dc]
    rl=np.r_[20000,Z.low_envelope];ru=np.r_[20000,Z.high_envelope];i,j=np.triu_indices(len(V));xx=np.stack([ll[i],uu[i],np.clip(ll[j]/dc,ll[i],uu[i])]);yy=np.maximum(ll[j],dc*xx);late_bound=float(((yy+rl[j])/(xx+ru[i])).min()-1);assert late_bound<=daily_dd+1e-7
   events.append(dict(date=d,last=last,mode=mode,cohort=cohort,scenario=sc,basket=basket,arm=arm,days=len(Z),base=native5/50000-1,primary=native3/30000-1,base5m_dd=b.marked_dd,primary5m_dd=a.marked_dd,candidate=nav/50000-1,liquidated=liquid_nav/50000-1,continuous_reserve=cont_nav/50000-1,reserve_return=reserve/20000-1,delta=(nav-native5)/50000,liquid_delta=(liquid_nav-native5)/50000,continuous_delta=(cont_nav-native5)/50000,conditional_bound=bounds,late_daily_dd=daily_dd,late_5m_bound=late_bound,base_seats=b.firstseats,primary_seats=a.firstseats))
   Z['event']=d;Z['cohort']=cohort;out.append(Z)
   for q in orders[o0:]:q['event']=d;q['native_scenario']=sc
   for q in actlog[a0:]:q['event']=d;q['native_scenario']=sc
   ledger.append(dict(date=d,basket=basket,arm=arm,scenario=sc,error=checks[-1]['error'],cash_min=checks[-1]['min_cash']))
J=pd.DataFrame(events);J.to_csv(O/'paired_events.csv',index=False);pd.concat(out,ignore_index=True).to_csv(O/'reset_reserve_daily.csv',index=False);pd.DataFrame(ledger).to_csv(O/'ledger_checks.csv',index=False);pd.DataFrame([q for q in orders if 'event' in q]).to_csv(O/'reset_orders.csv',index=False);pd.DataFrame([q for q in actlog if 'event' in q]).to_csv(O/'reset_actions.csv',index=False)
out=[];ci=[]
for key,T in J.groupby(['basket','arm','scenario']):
 for label,V in [('all',T),('2020',T[T.cohort=='2020']),('old',T[T.cohort=='old']),('late',T[T.cohort=='late']),('dip',T[T['mode']=='dip']),('jump',T[T['mode']=='jump'])]:
  for arm in ['candidate','liquidated','continuous_reserve']:
   q=V[arm]-V.base;out.append(dict(basket=key[0],arm=key[1],scenario=key[2],period=label,mark=arm,dates=len(V),base=V.base.mean(),candidate=V[arm].mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,worse=(q<0).mean(),base_dd=V.base5m_dd.mean(),conditional_worst_bound=V.conditional_bound.min()))
   if len(V)>=8:
    G=pd.DataFrame({'g':V.date.map(di)//60,'d':q}).groupby('g').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);s=G[rng.integers(0,len(G),(5000,len(G)))].sum(1);v=s[:,0]/s[:,1];ci.append(dict(basket=key[0],arm=key[1],scenario=key[2],period=label,mark=arm,dates=len(V),delta=q.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False);pd.DataFrame(ci).to_csv(O/'block_ci.csv',index=False);(O/'result.json').write_text(json.dumps(dict(dates=J.date.nunique(),paths=len(J),all_settled=True,ledger_max_error=max(x['error'] for x in ledger),source_code_sha=hashlib.sha256(orig.encode()).hexdigest()),indent=2));print(U.query("scenario=='joint' and mark=='liquidated' and arm in ['gold','cash'] and period in ['all','late','2020','old']")[['basket','arm','period','dates','base','candidate','delta','trim3']].round(5).to_string(index=False));print(J.query("cohort=='late' and scenario=='joint' and basket=='A' and arm=='gold'")[['date','base','candidate','liquidated','continuous_reserve','late_daily_dd','late_5m_bound','base5m_dd']].round(5).to_string(index=False),flush=True)

