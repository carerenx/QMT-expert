def fee(g,side,drag):return max(5.,g*.0003)+g*(.00152+(.0005 if side<0 else 0.)+drag)
def valid(j,m,k):
 if not qual[j,k]:return False
 z=bars[j,m,k];x=z[4];return bool(np.isfinite(z).all() and x>0 and z[2]-.011<=z[5]/x<=z[1]+.011 and z[2]<=z[1])
def factor(ev):
 if ev.mode!='dip' or policy=='base':return 1.
 if policy in ['all_half','all_residual_half']:return .5
 return 1. if breadth[ev.date]<=.2 else .5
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
 cash=float(capital);qty=np.zeros(5,np.int64);bud=allocated(np.full(5,capital*(.5 if ev.mode=='dip' else 1)/5),start,idx,ev,drag);due={};curve=[cash];min_cash=cash;ord0=len(orders);dn=0;corp=0;locked={};blocked=False;marked=True;firstseats=0;max_abs_check=0.;nfill=0
 for j in range(start,min(start+hold+6,len(days))):
  day=days[j];rel=j-start;initial=qty.copy();opening_available=qty.copy();position_prev=qty.copy();pre_cash=cash
  locked={q:x for q,x in locked.items() if day<x[0]}
  for q,k in enumerate(idx):
   if qty[q]<=0 or j==start:continue
   c=C[k];x=action.get((c,day));before=int(qty[q])
   if x is not None:
    gross=float(x.get('gross',0.));split=float(x.get('split',1.));virtual=float(x.get('virtual',gross));vsplit=float(x.get('virtual_split',split));net=before*(gross*.8-float(x.get('bonus_tax',0.)));corp+=1
    if abs((price[j-1,k]-virtual)/vsplit-ref[j,k])>.0051:
     issues.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='proof_reference_conflict',prior=price[j-1,k],reference=ref[j,k]));blocked=True;continue
    if net:
     if x.get('payment') not in globaldi:issues.append(dict(date=ev.date,group=ev.group,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='unknown_payment'));blocked=True;continue
     pay=calendar[min(globaldi[x['payment']]+1,len(calendar)-1)];due[pay]=due.get(pay,0.)+net
    if split!=1:
     extra0=before*(split-1);extra=int(round(extra0));listed=x.get('listing')
     if not listed or listed not in globaldi or abs(extra-extra0)>1e-6:
      issues.append(dict(date=ev.date,group=ev.group,capital=capital,scenario=label,policy=policy,day=day,code=c,reason='unknown_listing_or_rounding'));blocked=True;continue
     qty[q]+=extra
     if listed>day:locked[q]=(listed,extra)
   elif np.isfinite(ref[j,k]) and np.isfinite(price[j-1,k]) and abs(ref[j,k]-price[j-1,k])>.0051:
    issues.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,capital=capital,scenario=label,policy=policy,day=day,code=c,prior=price[j-1,k],reference=ref[j,k],reason='unverified_entitlement'));blocked=True
  opening_available=qty.copy()
  for q,x in locked.items():opening_available[q]-=x[1]
  if blocked:break
  for d in list(due):
   if d<=day:cash+=due.pop(d)
  if rel==3 and confirm:
   # Current 10am completed actual bar known; no future bar price in allocation.
   marks=np.array([bars[j,5,k,3] if qual[j,k] and np.isfinite(bars[j,5,k,3]) else price[j-1,k] for k in idx]);assert np.isfinite(marks).all()
   nav0=cash+float(qty@marks);gap=np.maximum(0.,nav0/5-qty*marks);bud=allocated(gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap,j,idx,ev,drag)
  side=1 if rel<hold else -1
  tod=[];beforecash=cash;opening_qty=qty.copy()
  for m in range(48):
   if 6+delay<=m<=22: #10:05–11:25 actual five-minute end
    for q,k in enumerate(idx):
     if side<0 and opening_available[q]<=0:continue
     if side>0 and bud[q]<=0:continue
     if not (valid(j,m-1,k) and valid(j,m,k)) or not active[j,k] or (side>0 and st[j,k]) or not np.isfinite(ref[j,k]) or ref[j,k]<=0:continue
     prev=bars[j,m-1,k];bar=bars[j,m,k];maxq=int(min(prev[4],bar[4])*.01*flow)
     if side>0:
      lim=math.floor(min(prev[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100;px=round(float(bar[1]),2)
      if px>lim+1e-8 or px<bar[2]-.0051:continue
      n=min(maxq//100*100,int(min(cash,bud[q])/(100*px))*100)
      while n>0 and n*px+fee(n*px,side,drag)>min(cash,bud[q])+1e-8:n-=100
     else:
      lim=math.ceil(max(prev[3]*.99,ref[j,k]*(.955 if st[j,k] else .905))*100-1e-8)/100;px=round(float(bar[2]),2)
      if px<lim-1e-8 or px>bar[1]+.0051:continue
      n=int(qty[q]) if qty[q]<=maxq and qty[q]==opening_available[q] else min(int(opening_available[q])//100*100,maxq//100*100)
     if n<=0:continue
     g=n*px;f=fee(g,side,drag);assert n<=maxq and (n%100==0 or side==-1 and n==qty[q]) and bar[2]-.0051<=px<=bar[1]+.0051
     if side<0:assert n<=opening_available[q];opening_available[q]-=n
     qty[q]+=side*n;cash-=side*g+f
     if side>0:bud[q]-=g+f
     assert cash>=-1e-6 and qty[q]>=0
     rec=dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,mode=ev.mode,capital=capital,scenario=label,policy=policy,day=day,code=C[k],side=side,bar_end=int(grid[m]),qty=n,price=px,fee=f,limit=lim,cap=maxq,cash_after=cash);orders.append(rec);tod.append(rec);nfill+=1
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
  nav=cash+sum(due.values())+float(qty@price[j,idx]);assert np.isfinite(nav) and nav>0;curve.append(nav);min_cash=min(min_cash,cash);dn+=1
  if j==start:firstseats=int((qty>0).sum())
  daily.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,capital=capital,scenario=label,policy=policy,day=day,mode=ev.mode,phase='hold' if rel<hold else 'exit',cash=cash,due=sum(due.values()),nav=nav,qty=' '.join(str(x) for x in qty),marked_5m=marked))
  if rel>=hold and not qty.any() and not due:break
 settled=not blocked and not qty.any() and not due;V=np.array(curve);d0=float((V/np.maximum.accumulate(V)-1).min());ret=cash/capital-1 if settled else np.nan
 checks.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,capital=capital,scenario=label,policy=policy,orders=len(orders)-ord0,fills=nfill,max_error=max_abs_check,min_cash=min_cash))
 return dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,mode=ev.mode,capital=capital,scenario=label,policy=policy,confirmed=confirm,picks=ev.picks,days=dn,firstseats=firstseats,settled=settled,ret=ret,marked_ret=V[-1]/capital-1,marked_dd=d0,all_held_5m_marked=marked,orders=len(orders)-ord0,corp=corp,remaining_shares=int(qty.sum()),cash=cash)
