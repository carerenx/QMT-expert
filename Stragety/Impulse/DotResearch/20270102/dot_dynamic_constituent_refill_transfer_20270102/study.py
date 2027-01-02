from pathlib import Path
import json,hashlib,math
import pandas as pd,numpy as np
R=Path.cwd();P=R/'research/dot_dynamic_constituent_independent_hf_20270102';O=R/'research/dot_dynamic_constituent_refill_transfer_20270102';O.mkdir(parents=True,exist_ok=True);D=R/'repo/Stragety/Impulse/DotResearch/20270102';F0=R/'data/frozen_targets.csv'
protocol=dict(scope='Separate pre-registered t+3 refill mechanism transfer into the same audited historical dynamic groups; original engine otherwise unchanged. Base initial half capital in all variants. Confirmation rules old ETF, no refill, fixed refill, ETF OR breadth repair, ETF OR sector repair, ETF AND both. All features at prior third-day close before day4 order. Compare same day/cap/end actual conditional original, 2020 vs old/new period, trim best three dates, no post-outcome source changes. Frozen strict-fresh historical dynamic HS300/ZZ500 targets of report271, old44 dates 88 groups; independent actual HF 241-minute raw aggregated to 48 genuine 5-minute bars, exact frozen quote and TDX day/rights audited. Primary source exact 0.0051 price, 1% amount/vol, signal exact & ref match. Secondary explicitly labeled one-tick cross-source sensitivity <=0.0101 and unchanged eligibility, no clock shift, same rule. Qualification all active scheduled holding days through scheduled exit, not using outcome or future retry quote to select winners; if extra retries/held missing, fail/incomplete. Preserve all frozen five seats (no substitute), predecessor original actual 10am mode/recovery confirm from independently validated original true5m event summaries. Stock true ST future from Windows actual BaoStock not available; historical qtrade status source exact file hash, raw price/refs crossmatch, but historical_pit_certified False. Require known vendor non-ST active through scheduled exit, label advisory not independent confirmed, no promotion or exact original policy reproduction claim. Unknown or ST quote blocks. Same original fixed 12/3-day hold, dip half at first equal budget, remaining budget persists, t+3 confirmed refill, 5m 10:05–11:25, normal/joint half capacity one extra bar, original min5/.03%+0.152% friction, .05% stamp sell, joint extra0.1%; actual high buy and low sell with prior quote 1% and true reference9.5% limit, round lots100 T+1, no fake fill. Dividend actual issuer net20% model, payment date normal, joint delay1 session. Three capitals2/3/5w; base and preexisting narrow half/residual narrow (not optimize). Actual independent source 1m aggregated only, no live or new signals unlocked. Same-date original true5m reset outcomes 3/5w; separate policy source and compare eligible vs excluded original returns. All data and status failures reported, no outcome-based filtering.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));T=pd.read_csv(F0);G=pd.read_csv(P/'hf_group_audit.csv');W=pd.read_csv(P/'frozen_windows.csv',dtype={'code':str});A=pd.read_csv(P/'tdx_window_daily.csv',dtype={'code':str});Q=pd.read_csv(P/'status_crosscheck.csv',dtype={'code':str,'is_st':str});A=A.merge(Q[['symbol','date','advisory_nonst_trade']],on=['symbol','date'],validate='one_to_one',how='left').set_index(['symbol','date']);cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)};grid=np.r_[575:691:5,785:901:5];assert len(grid)==48
B0=[]
for co,fn in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old_exact','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv')]:
 B=pd.read_csv(D/fn);B['cohort']=co;B0.append(B)
B=pd.concat(B0,ignore_index=True);assert B.groupby('date').confirmed.nunique().max()==1
E=G.merge(T[['date','group','picks','prior_b5','state_pool','cohort','hold']],on=['date','group'],validate='one_to_one');E['status_scheduled']=False
for i,a in E.iterrows():
 ix=[('sz.' if c.startswith('00') else 'sh.')+c for c in a.picks.split()];ds=cal[di[a.date]:di[a.date]+int(a.hold)+1];E.loc[i,'status_scheduled']=all(bool(A.loc[(c,d),'advisory_nonst_trade']) for c in ix for d in ds)
E['primary_eligible']=E.scheduled_verified&E.status_scheduled;E['tick_eligible']=E.scheduled_tick_verified&E.status_scheduled;E.to_csv(O/'eligibility.csv',index=False)
orders=[];daily=[];issues=[];checks=[];results=[];ACT=[]
RP=pd.read_csv(R/'research/dot_pulse_refill_repair_confirmation_20270102/repair_features.csv').set_index('date')
SX=pd.read_csv(R/'research/dot_sector_etf_actual_daily_source_20270102/adjusted_daily.csv',dtype={'code':str}).pivot(index='date',columns='code',values='signal_index').reindex(cal);BR=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal)
def refill_flags(date,old):
 j=di[date];a=BR.b5.iloc[j-1];b=BR.b5.iloc[j+2];breadth=bool(b>.2 and b>a);r=SX.iloc[j+2]/SX.iloc[j]-1;sector=bool(r.notna().all() and (r>0).sum()>=4)
 return {'base':old,'no_refill':False,'fixed_refill':True,'breadth_or':old or breadth,'sector_or':old or sector,'both_and':old and breadth and sector}
def fee(g,side,drag):return max(5.,g*.0003)+g*(.00152+(.0005 if side<0 else 0.)+drag)
def run(ev,capital,label,policy,quality_mode):
 start=di[ev.date];hold=int(ev.hold);names=ev.picks.split();syms=[('sz.' if c.startswith('00') else 'sh.')+c for c in names];days=cal[start:min(start+hold+6,di['2026-08-06']+1)];confirm0=bool(B[B.date==ev.date].confirmed.iloc[0]);assert ev.mode=='dip';confirm=refill_flags(ev.date,confirm0)[policy]
 bar=np.full((len(days),48,5,6),np.nan);obs=np.zeros((len(days),5),bool);qual=obs.copy();status=obs.copy();price=np.full((len(days),5),np.nan);ref=price.copy();ca=price.copy();pay={}
 qc='quality' if quality_mode=='strict' else 'quality_tick'
 for k,sym in enumerate(syms):
  R0=pd.read_parquet(P/'aggregates'/(sym+'.parquet'))
  for j,d in enumerate(days):
   x=A.loc[(sym,d)];price[j,k]=x.close;ref[j,k]=x.reference;status[j,k]=bool(x.advisory_nonst_trade);ca[j,k]=x.cash_net
   if np.isfinite(ca[j,k]) and ca[j,k]>0:
    p=x.payment;assert p in di;pay[j,k]=cal[min(di[p]+(1 if label!='normal' else 0),len(cal)-1)]
   V=R0[R0.date==d]
   if len(V)==48:bar[j,:,k]=V[['open','high','low','close','volume','amount']].to_numpy();obs[j,k]=True;qual[j,k]=bool(V[qc].all() and x.reference_verified)
 flow=1. if label=='normal' else .5;drag=0. if label=='normal' else .001;delay=0 if label=='normal' else 1
 def valid(j,m,k):
  if not qual[j,k] or not status[j,k]:return False
  z=bar[j,m,k];x=z[4];return bool(np.isfinite(z).all() and x>0 and z[2]-.011<=z[5]/x<=z[1]+.011 and z[2]<=z[1])
 fac=1. # identical original half initial budget; no narrow-state budget changes
 def allocated(old,j):
  old=np.asarray(old,float)
  if fac==1:return old.copy()
  if policy=='half_narrow':return old*fac
  need=[];floor=[]
  for k in range(5):
   b=bar[j,5,k];p=math.floor(min(b[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100 if qual[j,k] and np.isfinite(b[3]) and b[4]>0 else np.inf
   c0=p*100+fee(p*100,1,drag) if np.isfinite(p) else np.inf;need.append(c0);floor.append(min(old[k],math.ceil(c0*102+1e-6)/100) if np.isfinite(c0) and old[k]+1e-8>=c0 else 0.)
  f=np.array(floor);new=f+(old-f)*fac;assert ((old+1e-8>=np.array(need))==(new+1e-8>=np.array(need))).all();return new
 cash=float(capital);qty=np.zeros(5,np.int64);bud=allocated(np.full(5,capital*(.5 if ev.mode=='dip' else 1.)/5),0);due={};curve=[cash];mincash=cash;ord0=len(orders);act0=len(ACT);dn=0;blocked=False;marked=True;firstseats=0;err=0.;key=dict(date=ev.date,group=ev.group,mode=ev.mode,capital=capital,scenario=label,policy=policy,quality_mode=quality_mode)
 for j,d in enumerate(days):
  opening_available=qty.copy()
  for k in np.flatnonzero(qty):
   x=A.loc[syms[k],d];assert x.active
   if not bool(x.reference_verified):blocked=True;issues.append(dict(**key,day=d,code=names[k],reason='unverified_reference'));break
   if np.isfinite(ca[j,k]) and ca[j,k]>0:
    pay0=pay[j,k];v=qty[k]*ca[j,k];due[pay0]=due.get(pay0,0.)+v;ACT.append(dict(**key,day=d,code=names[k],shares=int(qty[k]),net=v,payment=pay0))
  if blocked:break
  for p in list(due):
   if p<=d:cash+=due.pop(p)
  if j==3 and confirm:
   marks=np.array([bar[j,5,k,3] if qual[j,k] and np.isfinite(bar[j,5,k,3]) else price[j-1,k] for k in range(5)]);assert np.isfinite(marks).all();nav0=cash+qty@marks;gap=np.maximum(0.,nav0/5-qty*marks);bud=allocated(gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap,j)
  side=1 if j<hold else -1;beforecash=cash;beforeqty=qty.copy();tod=[]
  for m in range(48):
   if 6+delay<=m<=22:
    for k in range(5):
     if side<0 and qty[k]<=0 or side>0 and bud[k]<=0:continue
     if not(valid(j,m-1,k) and valid(j,m,k)) or not np.isfinite(ref[j,k]) or ref[j,k]<=0:continue
     prev=bar[j,m-1,k];z=bar[j,m,k];maxq=int(min(prev[4],z[4])*.01*flow)
     if side>0:
      lim=math.floor(min(prev[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100;px=round(float(z[1]),2)
      if px>lim+1e-8 or px<z[2]-.0051:continue
      q=min(maxq//100*100,int(min(cash,bud[k])/(100*px))*100)
      while q>0 and q*px+fee(q*px,side,drag)>min(cash,bud[k])+1e-8:q-=100
     else:
      lim=math.ceil(max(prev[3]*.99,ref[j,k]*.905)*100-1e-8)/100;px=round(float(z[2]),2)
      if px<lim-1e-8 or px>z[1]+.0051:continue
      q=int(qty[k]) if qty[k]<=maxq else min(int(qty[k]),maxq//100*100)
     if q<=0:continue
     g=q*px;f=fee(g,side,drag);assert q<=maxq and (q%100==0 or side==-1 and q==qty[k])
     if side<0:assert q<=opening_available[k];opening_available[k]-=q
     qty[k]+=side*q;cash-=side*g+f
     if side>0:bud[k]-=g+f
     assert cash>=-1e-6 and qty[k]>=0
     rec=dict(**key,day=d,code=names[k],side=side,bar_end=int(grid[m]),qty=q,price=px,fee=f,limit=lim,cap=maxq,cash_after=cash);orders.append(rec);tod.append(rec)
   mv=0.
   for k in np.flatnonzero(qty):
    if obs[j,k] and np.isfinite(bar[j,m,k,3]):mv+=qty[k]*bar[j,m,k,3]
    else:marked=False;mv+=qty[k]*price[j,k]
    if not qual[j,k] or not status[j,k]:marked=False
   curve.append(cash+sum(due.values())+mv)
  # Reconcile independent order journal with day-level opening holdings, including dividends.
  cc=beforecash;pp=beforeqty.copy()
  for z in tod:
   k=names.index(z['code']);pp[k]+=z['side']*z['qty'];cc-=z['side']*z['qty']*z['price']+z['fee'];assert cc>=-1e-6 and pp[k]>=0
  err=max(err,abs(cc-cash),float(np.max(abs(pp-qty))));assert err<1e-6
  nav=cash+sum(due.values())+qty@price[j];assert np.isfinite(nav) and nav>0;curve.append(nav);mincash=min(mincash,cash);dn+=1
  if j==0:firstseats=int((qty>0).sum())
  daily.append(dict(**key,day=d,phase='hold' if j<hold else 'exit',cash=cash,due=sum(due.values()),nav=nav,qty=' '.join(str(x) for x in qty),marked_5m=marked))
  if j>=hold and not qty.any() and not due:break
 v=np.array(curve);settled=not blocked and not qty.any() and not due;checks.append(dict(**key,orders=len(orders)-ord0,ledger_error=err,min_cash=mincash))
 return dict(**key,picks=ev.picks,cohort=ev.cohort,state_pool=ev.state_pool,confirmed=confirm,days=dn,firstseats=firstseats,settled=settled,ret=cash/capital-1 if settled else np.nan,marked_ret=v[-1]/capital-1,marked_dd=(v/np.maximum.accumulate(v)-1).min(),all_held_5m_marked=marked,orders=len(orders)-ord0,corp=len(ACT)-act0,remaining_shares=int(qty.sum()))
for ev in E[E.tick_eligible & (E['mode']=='dip')].itertuples():
 for q in (['strict','tick'] if ev.primary_eligible else ['tick']):
  for cap in [30000,50000]:
   for sc in ['normal','joint']:
    for pol in ['base','no_refill','fixed_refill','breadth_or','sector_or','both_and']:results.append(run(ev,cap,sc,pol,q))
V=pd.DataFrame(results);V.to_csv(O/'rounds.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False);pd.DataFrame(daily).to_csv(O/'daily.csv',index=False);pd.DataFrame(issues,columns=['date','group','mode','capital','scenario','policy','quality_mode','day','code','reason']).to_csv(O/'issues.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False);pd.DataFrame(ACT).to_csv(O/'actions.csv',index=False)
if len(V):
 W=V[(V.settled)&V.all_held_5m_marked];base=W[W.policy=='base'];W0=base.merge(B[['date','capital','scenario','ret','marked_dd','firstseats']].rename(columns={'ret':'native_ret','marked_dd':'native_dd','firstseats':'native_seats'}),on=['date','capital','scenario'],how='inner');W0['delta']=W0.ret-W0.native_ret;W0.to_csv(O/'native_same_date_pairs.csv',index=False)
 U=[]
 for key,T0 in W0.groupby(['quality_mode','capital','scenario','mode','group']):
  for label,Z in [('all',T0),('2020',T0[T0.cohort=='2020_extra']),('old',T0[T0.cohort=='old_exact'])]:
   if Z.empty:continue
   q=Z.delta.to_numpy();U.append(dict(quality=key[0],capital=key[1],scenario=key[2],mode=key[3],group=key[4],period=label,dates=len(Z),candidate=Z.ret.mean(),native=Z.native_ret.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,candidate_dd=Z.marked_dd.mean(),native_dd=Z.native_dd.mean(),candidate_seats=Z.firstseats.mean(),native_seats=Z.native_seats.mean()))
 pd.DataFrame(U).to_csv(O/'native_summary.csv',index=False)
 K=['date','group','mode','capital','scenario','quality_mode'];p=base[K+['ret','marked_dd','firstseats']].rename(columns={'ret':'base_ret','marked_dd':'base_dd','firstseats':'base_seats'});J=W.merge(p,on=K);J['delta']=J.ret-J.base_ret;J['dd_delta']=J.marked_dd-J.base_dd;J.to_csv(O/'budget_pairs.csv',index=False)
 # All strict candidate groups matched vs excluded original calendar, no return-selected training.
 dispo=E[['date','group','primary_eligible','tick_eligible','mode','cohort']].merge(B[['date','capital','scenario','ret']],on='date');dispo.to_csv(O/'selection_coverage.csv',index=False)
res=dict(available_groups=int((E.downloaded_seats==5).sum()),strict_eligible=int(E.primary_eligible.sum()),tick_eligible=int(E.tick_eligible.sum()),paths=len(V),settled=int(V.settled.sum()) if len(V) else 0,fully_marked=int((V.settled&V.all_held_5m_marked).sum()) if len(V) else 0,orders=len(orders),max_ledger_error=max([x['ledger_error'] for x in checks],default=0.))
(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

