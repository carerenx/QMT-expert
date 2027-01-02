from pathlib import Path
import json,hashlib,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_true_5m_dip_partial_exit_20270102/late';O.mkdir(exist_ok=True);P=R/'dot_baostock_5m_native_stock_gap_audit_20270102'
protocol=dict(scope='four true 5-minute original105 historical late events from verified actual stock/ETF source (9/22 jump;10/9,10/27,11/19 dips), frozen actual prior daily reference ranks and native clock proxy. Separate reset 3/5w accounts, no synthetic 1m, no continuous account or live order. Dip half at start, initial budgets pinned equal; after day2 closing ETF recovery from 10am entry >0, refill day3 to full equal position value, jump full. Hold12/3, retry needed exit max5 trading days.',execution='first order after completed 10:00 five-minute bar, actual 10:05–11:25 prior completed bar price/volume, pessimistic fill actual high buy/low sell if inside computed 1% quote/9.5% reference limit. 1% min prior/current volume, round lot buys and odd-lot full exits only, no same-day sell, cash constraints. Stock commission minimum 5 or .03%, transfer+conservative slip .00152, stamp .0005 sell; joint half volume and one 5m delay, extra .001 notional drag separate from recorded historical fill price. No real 1m order state/2-minute delay claims.',actions='002241 2026-11-04 actual issuer 2026-069 cash .15/gross held, conservative .12 net, exchange virtual .1480664, payment 11/4+1 availability stress; no other candidate held corporate action unless identified. Unknown reference difference on held stock blocks path, no invented cash or shares.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));(O/'issuer_proof.json').write_text(json.dumps(dict(code='002241',ex='2026-11-04',record='2026-11-03',gross=.15,virtual_reference=.1480664,net=.12,actual_payment='2026-11-04',conservative_available='2026-11-05',source='https://static.cninfo.com.cn/finalpage/2026-10-27/1225626226.PDF'),indent=2))
A=np.load(P/'native_5m_local.npz',allow_pickle=False);days=A['dates'].tolist();C=A['codes'].tolist();bars=A['bars'];obs=A['observed'];qual=A['quality'];price=A['price'];ref=A['reference'];active=A['active'];st=A['st'];ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(days)};grid=np.r_[575:691:5,785:901:5];assert len(grid)==48
E=np.cumprod(price[:,0]/ref[:,0]);plans=pd.read_csv(P/'rank_summary.csv');plans=plans[plans['mode']=='dip'].copy()
B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].reset_index(drop=True);bd={d:j for j,d in enumerate(B.date)};breadth={d:float(B.iloc[bd[d]-1].b5) for d in plans.date};policy='base'
(O/'breadth_prior.csv').write_text(pd.DataFrame([dict(date=d,prior_b5=b,broad=b<=.2) for d,b in breadth.items()]).to_csv(index=False))
orders=[];daily=[];results=[];issues=[];checks=[]
def fee(g,side,drag):return max(5.,g*.0003)+g*(.00152+(.0005 if side<0 else 0.)+drag)
def valid(j,m,k):
 if not qual[j,k]:return False
 z=bars[j,m,k];x=z[4];return bool(np.isfinite(z).all() and x>0 and z[2]-.011<=z[5]/x<=z[1]+.011 and z[2]<=z[1])
def factor(ev):return 1.
def allocated(old,j,idx,ev,drag):
 fac=factor(ev);old=np.asarray(old,float)
 if fac==1:return old.copy()
 if 'residual' not in policy:return old*fac
 need=[];floor=[]
 for q,k in enumerate(idx):
  b=bars[j,5,k];p=math.floor(min(b[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100 if qual[j,k] and np.isfinite(b[3]) and b[4]>0 else np.inf
  cost=p*100+fee(p*100,1,drag) if np.isfinite(p) else np.inf;need.append(cost)
  floor.append(min(old[q],math.ceil(cost*102+1e-6)/100) if np.isfinite(cost) and old[q]+1e-8>=cost else 0.)
 f=np.array(floor);new=f+(old-f)*fac;need=np.array(need);assert (new<=old+1e-8).all() and ((old+1e-8>=need)==(new+1e-8>=need)).all()
 return new
def run(ev,capital,label):
 start=di[ev.date];names=ev.picks.split();idx=[ci[c] for c in names];assert len(idx)==5
 hold=12 if ev.mode=='dip' else 3;flow=1. if label=='normal' else .5;drag=0. if label=='normal' else .001;delay=0 if label=='normal' else 1
 confirm=ev.mode=='dip' and E[start+2]/(E[start]*bars[start,5,0,3]/price[start,0])>1+1e-12
 cash=float(capital);qty=np.zeros(5,np.int64);bud=allocated(np.full(5,capital*(.5 if ev.mode=='dip' else 1)/5),start,idx,ev,drag);due={};curve=[cash];min_cash=cash;ord0=len(orders);dn=0;corp=0;blocked=False;marked=True;firstseats=0;max_abs_check=0.;nfill=0;pending=np.zeros(5,np.int64);trigger="";lastnav=float(capital);peaknav=float(capital);partial_fills=0;partial_shares=0
 for j in range(start,min(start+hold+6,len(days))):
  day=days[j];rel=j-start;initial=qty.copy();opening_available=qty.copy();position_prev=qty.copy();pre_cash=cash
  for q,k in enumerate(idx):
   if qty[q]<=0 or j==start:continue
   # Actual daily ex-reference different from previous raw close; only issuer-confirmed event is handled.
   if np.isfinite(ref[j,k]) and np.isfinite(price[j-1,k]) and abs(ref[j,k]-price[j-1,k])>.0051:
    if C[k]=='002241' and day=='2026-11-04':
     assert abs(price[j-1,k]-.1480664-ref[j,k])<=.0051;due['2026-11-05']=due.get('2026-11-05',0.)+qty[q]*.12;corp+=1
    else:issues.append(dict(date=ev.date,mode=ev.mode,capital=capital,scenario=label,policy=policy,day=day,code=C[k],prior_close=price[j-1,k],reference=ref[j,k],reason='unverified_entitlement'));blocked=True
  if blocked:break
  for d in list(due):
   if d<=day:cash+=due.pop(d)
  if rel>=4 and rel<hold and not trigger and policy!='base':
   signal=(policy=='target4' and lastnav>=capital*1.04) or (policy=='trailing4_2' and peaknav>=capital*1.04 and peaknav-lastnav>=capital*.02) or (policy=='calendar5' and rel==5)
   if signal:
    trigger=day;pending=(opening_available//200)*100;bud[:]=0.
  if rel==3 and confirm:
   # Current 10am completed actual bar known; no future bar price in allocation.
   marks=np.array([bars[j,5,k,3] if qual[j,k] and np.isfinite(bars[j,5,k,3]) else price[j-1,k] for k in idx]);assert np.isfinite(marks).all()
   nav0=cash+float(qty@marks);gap=np.maximum(0.,nav0/5-qty*marks);bud=allocated(gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap,j,idx,ev,drag)
  partial_day=bool(rel<hold and trigger and pending.any());side=-1 if rel>=hold or partial_day else 1
  tod=[];beforecash=cash;opening_qty=qty.copy()
  for m in range(48):
   if 6+delay<=m<=22: #10:05–11:25 actual five-minute end
    for q,k in enumerate(idx):
     if side<0 and qty[q]<=0:continue
     if side>0 and bud[q]<=0:continue
     if not (valid(j,m-1,k) and valid(j,m,k)) or not active[j,k] or st[j,k] or not np.isfinite(ref[j,k]) or ref[j,k]<=0:continue
     prev=bars[j,m-1,k];bar=bars[j,m,k];maxq=int(min(prev[4],bar[4])*.01*flow)
     if side>0:
      lim=math.floor(min(prev[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100;px=round(float(bar[1]),2)
      if px>lim+1e-8 or px<bar[2]-.0051:continue
      n=min(maxq//100*100,int(min(cash,bud[q])/(100*px))*100)
      while n>0 and n*px+fee(n*px,side,drag)>min(cash,bud[q])+1e-8:n-=100
     else:
      lim=math.ceil(max(prev[3]*.99,ref[j,k]*.905)*100-1e-8)/100;px=round(float(bar[2]),2)
      if px<lim-1e-8 or px>bar[1]+.0051:continue
      n=int(qty[q]) if qty[q]<=maxq else min(int(qty[q]),maxq//100*100)
     if partial_day:n=min(n,int(pending[q]),int(opening_available[q]//100)*100)
     if n<=0:continue
     g=n*px;f=fee(g,side,drag);assert n<=maxq and (n%100==0 or side==-1 and n==qty[q]) and bar[2]-.0051<=px<=bar[1]+.0051
     if side<0:assert n<=opening_available[q];opening_available[q]-=n
     if partial_day:pending[q]-=n;partial_fills+=1;partial_shares+=n
     qty[q]+=side*n;cash-=side*g+f
     if side>0:bud[q]-=g+f
     assert cash>=-1e-6 and qty[q]>=0
     rec=dict(date=ev.date,mode=ev.mode,capital=capital,scenario=label,policy=policy,day=day,code=C[k],side=side,bar_end=int(grid[m]),qty=n,price=px,fee=f,limit=lim,cap=maxq,cash_after=cash);orders.append(rec);tod.append(rec);nfill+=1
   # Actual 5m marks for held stock, missing mark flagged; independent daily close after every session.
   mv=0.
   for q,k in enumerate(idx):
    if qty[q]:
     if obs[j,k] and np.isfinite(bars[j,m,k,3]):mv+=qty[q]*bars[j,m,k,3]
     else:marked=False;mv+=qty[q]*price[j,k]
   curve.append(cash+sum(due.values())+mv)
  # Independent reconstruction from recorded actual simulated orders.
  cc=beforecash;pp=opening_qty.copy()
  for z in tod:
   q=names.index(z['code']);pp[q]+=z['side']*z['qty'];cc-=z['side']*z['qty']*z['price']+z['fee'];assert cc>=-1e-6 and pp[q]>=0
  er=max(abs(cc-cash),float(np.max(abs(pp-qty))));max_abs_check=max(max_abs_check,er);assert er<1e-6
  nav=cash+sum(due.values())+float(qty@price[j,idx]);assert np.isfinite(nav) and nav>0;curve.append(nav);min_cash=min(min_cash,cash);dn+=1;lastnav=nav;peaknav=max(peaknav,nav)
  if j==start:firstseats=int((qty>0).sum())
  daily.append(dict(date=ev.date,capital=capital,scenario=label,policy=policy,day=day,mode=ev.mode,phase='hold' if rel<hold else 'exit',cash=cash,due=sum(due.values()),nav=nav,qty=' '.join(str(x) for x in qty),marked_5m=marked))
  if rel>=hold and not qty.any() and not due:break
 settled=not blocked and not qty.any() and not due;V=np.array(curve);d0=float((V/np.maximum.accumulate(V)-1).min());ret=cash/capital-1 if settled else np.nan
 checks.append(dict(date=ev.date,capital=capital,scenario=label,policy=policy,orders=len(orders)-ord0,fills=nfill,max_error=max_abs_check,min_cash=min_cash))
 return dict(trigger=trigger,partial_fills=partial_fills,partial_shares=partial_shares,date=ev.date,mode=ev.mode,capital=capital,scenario=label,policy=policy,confirmed=confirm,picks=ev.picks,days=dn,firstseats=firstseats,settled=settled,ret=ret,marked_ret=V[-1]/capital-1,marked_dd=d0,all_held_5m_marked=marked,orders=len(orders)-ord0,corp=corp,remaining_shares=int(qty.sum()),cash=cash)
for e in plans.itertuples():
 for c in [30000,50000]:
  for sc in ['normal','joint']:
   for policy in ['base','target4','trailing4_2','calendar5']:results.append(run(e,c,sc))
for nm,ll in [('summary',results),('orders_local',orders),('daily_local',daily),('issues',issues),('ledger_checks',checks)]:pd.DataFrame(ll).to_csv(O/(nm+'.csv'),index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(results),settled=sum(x['settled'] for x in results),actual_5m_simulated_fills=len(orders),issues=len(issues),matrix_sha=hashlib.sha256((P/'native_5m_local.npz').read_bytes()).hexdigest()),indent=2));print(pd.DataFrame(results)[['date','mode','capital','scenario','confirmed','firstseats','settled','ret','marked_dd','orders','corp']].round(5).to_string(index=False),flush=True)


