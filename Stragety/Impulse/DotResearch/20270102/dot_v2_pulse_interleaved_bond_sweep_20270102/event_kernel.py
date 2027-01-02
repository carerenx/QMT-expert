"""Independent historical dynamic impulse execution kernel.
Offline only, reproduces Study326-style existing genuine 5-minute fixtures.
Uses observed price bounds, T+1 sellability, prior bar limit, fees, integer
lots, confirmed t+3 refill and corporate-action proof. No broker API.
The frozen model uses historical research cost assumptions, not live fees.
"""
from pathlib import Path
import argparse,json,hashlib,math
import numpy as np,pandas as pd
grid=np.r_[575:691:5,785:901:5]
POLICIES=("base","half_narrow","all_half","residual_narrow","all_residual_half")
def fee(g,side,drag):return max(5.,g*.0003)+g*(.00152+(.0005 if side<0 else 0.)+drag)
def valid(j,m,k,qual,bars):
 if not qual[j,k]:return False
 z=bars[j,m,k];x=z[4];return bool(np.isfinite(z).all() and x>0 and z[2]-.011<=z[5]/x<=z[1]+.011 and z[2]<=z[1])
def factor(ev,policy):
 if ev.mode!='dip' or policy=='base':return 1.
 if policy in ['all_half','all_residual_half']:return .5
 return 1. if ev.prior_b5<=.2 else .5
def allocated(old,j,idx,ev,drag,policy,bars,ref,qual):
 fac=factor(ev,policy);old=np.asarray(old,float)
 if fac==1:return old.copy()
 if 'residual' not in policy:return old*fac
 need=[];floor=[]
 for q,k in enumerate(idx):
  b=bars[j,5,k];p=math.floor(min(b[3]*1.01,ref[j,k]*1.095)*100+1e-8)/100 if qual[j,k] and np.isfinite(b[3]) and b[4]>0 else np.inf
  cost=p*100+fee(p*100,1,drag) if np.isfinite(p) else np.inf;need.append(cost)
  floor.append(min(old[q],math.ceil(cost*102+1e-6)/100) if np.isfinite(cost) and old[q]+1e-8>=cost else 0.)
 f=np.array(floor);new=f+(old-f)*fac;need=np.array(need);assert (new<=old+1e-8).all() and ((old+1e-8>=need)==(new+1e-8>=need)).all()
 return new
def run(fixture,ev,capital,label,policy,action,calendar,entry_floor=None,initial_cash=None,initial_due=None,bond_context=None):
 days,C,bars,obs,qual,price,ref,active,st=fixture
 ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(days)};globaldi={d:j for j,d in enumerate(calendar)}
 E=np.cumprod(price[:,0]/ref[:,0]);orders=[];daily=[];issues=[];checks=[]
 start=di[ev.date];names=ev.picks.split();idx=[ci[c] for c in names];assert len(idx)==5
 hold=12 if ev.mode=='dip' else 3;flow=1. if label=='normal' else .5;drag=0. if label=='normal' else .001;delay=0 if label=='normal' else 1
 confirm=False
 bc=bond_context;bn=int(bc["qty"]) if bc else 0;bond_orders=[]
 def bm(day,m=None):
    if not bc or bn==0:return 0.
    q=bc["ix"][day]
    if m is not None and bc["quality"][q] and np.isfinite(bc["bars"][q,m,3]) and bc["bars"][q,m,3]>0:return bn*float(bc["bars"][q,m,3])
    return bn*float(bc["reference"][day] if m is not None else bc["close"][day])
 def bvalid(x):
    return bool(np.isfinite(x).all() and (x[:4]>0).all() and x[4]>0 and x[2]-.002<=x[5]/x[4]<=x[1]+.002 and x[2]<=min(x[0],x[3])+1e-8 and x[1]+1e-8>=max(x[0],x[3]))
 cash=float(capital if initial_cash is None else initial_cash);qty=np.zeros(5,np.int64);bud=allocated(np.full(5,capital*(.5 if ev.mode=='dip' else 1)/5),start,idx,ev,drag,policy,bars,ref,qual);due=dict(initial_due or {});assert abs(cash+sum(due.values())+bm(ev.date,5)-capital)<1e-6;curve=[capital];min_cash=cash;ord0=len(orders);dn=0;corp=0;locked={};blocked=False;marked=True;firstseats=0;max_abs_check=0.;nfill=0
 for j in range(start,min(start+hold+6,len(days))):
  day=days[j];rel=j-start;initial=qty.copy();opening_available=qty.copy();position_prev=qty.copy();pre_cash=cash
  if bc and bn and j!=start and day in bc["actions"]:
   dv,sp,pay=bc["actions"][day];assert sp==1
   if dv:due[pay]=due.get(pay,0.)+bn*dv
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
  if rel==3 and ev.mode=='dip':
   # At this session prior t+2 close is available; do not determine confirmation before that.
   confirm=E[j-1]/(E[start]*bars[start,5,0,3]/price[start,0])>1+1e-12
  if rel==3 and confirm:
   # Current 10am completed actual bar known; no future bar price in allocation.
   marks=np.array([bars[j,5,k,3] if qual[j,k] and np.isfinite(bars[j,5,k,3]) else price[j-1,k] for k in idx]);assert np.isfinite(marks).all()
   nav0=cash+float(qty@marks)+bm(day,5);gap=np.maximum(0.,nav0/5-qty*marks);bud=allocated(gap*min(1.,(cash+bm(day,5))/gap.sum()) if gap.sum()>0 else gap,j,idx,ev,drag,policy,bars,ref,qual)
  side=1 if rel<hold else -1
  tod=[];beforecash=cash;opening_qty=qty.copy();opening_bond=bn
  for m in range(48):
   if (6+delay if rel>0 or entry_floor is None else max(6+delay,entry_floor))<=m<=22: #10:05–11:25 actual five-minute end
    for q,k in enumerate(idx):
     if side<0 and opening_available[q]<=0:continue
     if side>0 and bud[q]<=0:continue
     if not (valid(j,m-1,k,qual,bars) and valid(j,m,k,qual,bars)) or not active[j,k] or (side>0 and st[j,k]) or not np.isfinite(ref[j,k]) or ref[j,k]<=0:continue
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
   # Bond liquidation follows stock orders within this actual bar; the
   # proceeds are not available for an earlier/same-bar equity fill.
   if bc and bn and 6<=m<=22:
    bi=bc["ix"][day];b0=bc["bars"][bi,m-1];b1=bc["bars"][bi,m]
    if bc["quality"][bi] and bvalid(b0) and bvalid(b1):
     cap=int(min(b0[4],b1[4])*.01*flow);n=min(bn,cap)
     if n<bn:n=n//100*100
     if n>0:
      px=round(float(b1[2]),3);g=n*px;f=max(5.,g*.0003)+g*(.0015 if label=="joint" else .0005)
      bn-=n;cash+=g-f;assert bn>=0 and n<=cap and cash>=-1e-6
      bro=dict(date=day,code=bc["code"],side=-1,qty=n,price=px,fee=f,bar_end=int(grid[m]),cap=cap,reason="active_signal_interleave",cash_after=cash)
      tod.append(bro);bond_orders.append(bro)
   # Actual 5m marks for held stock, missing mark flagged; independent daily close after every session.
   mv=0.
   for q,k in enumerate(idx):
    if qty[q]:
     if obs[j,k] and np.isfinite(bars[j,m,k,3]):mv+=qty[q]*bars[j,m,k,3]
     else:marked=False;mv+=qty[q]*price[j,k]
   curve.append(cash+sum(due.values())+mv+bm(day,m))
  # Independent reconstruction from recorded actual simulated orders.
  cc=beforecash;pp=opening_qty.copy();bb=opening_bond
  for z in tod:
   if bc and z["code"]==bc["code"]:bb+=z["side"]*z["qty"];assert bb>=0
   else:
    q=names.index(z['code']);pp[q]+=z['side']*z['qty'];assert pp[q]>=0
   cc-=z['side']*z['qty']*z['price']+z['fee'];assert cc>=-1e-6
  er=max(abs(cc-cash),float(np.max(abs(pp-qty))),abs(bb-bn));max_abs_check=max(max_abs_check,er);assert er<1e-6
  nav=cash+sum(due.values())+float(qty@price[j,idx])+bm(day);assert np.isfinite(nav) and nav>0;curve.append(nav);min_cash=min(min_cash,cash);dn+=1
  if j==start:firstseats=int((qty>0).sum())
  daily.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,capital=capital,scenario=label,policy=policy,day=day,mode=ev.mode,phase='hold' if rel<hold else 'exit',cash=cash,due=sum(due.values()),nav=nav,qty=' '.join(str(x) for x in qty),marked_5m=marked,bond_qty=bn,bond_value=bm(day)))
  if rel>=hold and not qty.any() and not due:break
 settled=not blocked and not qty.any() and not due;V=np.array(curve);d0=float((V/np.maximum.accumulate(V)-1).min());ret=V[-1]/capital-1 if settled else np.nan
 checks.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,capital=capital,scenario=label,policy=policy,orders=len(orders)-ord0,fills=nfill,max_error=max_abs_check,min_cash=min_cash))
 result=dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,mode=ev.mode,capital=capital,scenario=label,policy=policy,confirmed=confirm,picks=ev.picks,days=dn,firstseats=firstseats,settled=settled,ret=ret,marked_ret=V[-1]/capital-1,marked_dd=d0,all_held_5m_marked=marked,orders=len(orders)-ord0,corp=corp,remaining_shares=int(qty.sum()),cash=cash,bond_remaining=bn,bond_orders=bond_orders)

 return result,orders,daily,issues,checks


def fixture_from_file(path,sha):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
    with np.load(path) as a:
        return (a["dates"].tolist(),a["codes"].tolist(),a["bars"],a["observed"],a["quality"],a["price"],a["reference"],a["active"],a["st"])

def compare(new,old,keys,name):
    assert len(new)==len(old),(name,len(new),len(old))
    new=new.sort_values(keys).reset_index(drop=True);old=old.sort_values(keys).reset_index(drop=True)
    assert set(new.columns)==set(old.columns),(name,new.columns,old.columns)
    old=old[new.columns]
    pd.testing.assert_frame_equal(new,old,check_dtype=False,check_exact=False,rtol=1e-10,atol=1e-8)
    return len(new)

def replay(root,out,verify=True):
    targets=root/"dot_historical_constituent_true_5m_source_20270102"
    source=root/"dot_historical_constituent_true_5m_audit_20270102"
    original=root/"dot_historical_constituent_true_5m_execution_20270102"
    corporate=root/"dot_historical_constituent_action_audit_20270102"
    T=pd.read_csv(targets/"frozen_targets.csv")
    M=pd.read_csv(source/"matrix_manifest.csv")
    assert len(T)==len(M)
    plans=T.merge(M,on=["date","group"],validate="one_to_one")
    F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv")
    calendar=F[F.excluded_group==-1].date.tolist()
    proof=json.loads((corporate/"issuer_proof.json").read_text(encoding="utf-8-sig"))
    action={(x["code"],x["ex"]):x for x in proof};assert len(action)==len(proof)
    results=[];orders=[];daily=[];issues=[];checks=[];skipped=[]
    for ev in plans.itertuples():
        if not ev.clean:
            skipped.append(dict(date=ev.date,group=ev.group,cohort=ev.cohort,fresh=ev.fresh,reason="source_active_day_quality"))
            continue
        fixture=fixture_from_file(source/"matrices"/ev.file,ev.sha)
        for cap in (30000,50000):
          for label in ("normal","joint"):
           for policy in POLICIES:
            r,o,d,i,c=run(fixture,ev,cap,label,policy,action,calendar)
            results.append(r);orders.extend(o);daily.extend(d);issues.extend(i);checks.extend(c)
    out.mkdir(parents=True,exist_ok=True)
    datasets={"summary":pd.DataFrame(results),"orders_local":pd.DataFrame(orders),"daily_local":pd.DataFrame(daily),"issues":pd.DataFrame(issues),"ledger_checks":pd.DataFrame(checks),"skipped":pd.DataFrame(skipped)}
    for n,v in datasets.items():v.to_csv(out/(n+".csv"),index=False)
    key=["date","group","capital","scenario","policy"]
    verified={}
    if verify:
        for n,k in [("summary",key),("orders_local",key+["day","bar_end","code","side"]),("daily_local",key+["day"]),("ledger_checks",key),("skipped",["date","group"])]:
            old=pd.read_csv(original/(n+".csv"),dtype={"code":str,"picks":str,"qty":str} if n=="daily_local" else {"code":str,"picks":str})
            # exact position quantity strings only in day ledger; order qty numeric.
            verified[n]=compare(datasets[n],old,k,n)
        assert len(issues)==0
    result=dict(paths=len(results),settled=sum(x["settled"] for x in results),fills=len(orders),issues=len(issues),source_skipped_groups=len(skipped),verified=verified,max_ledger_error=max(x["max_error"] for x in checks),min_cash=min(x["min_cash"] for x in checks))
    (out/"result.json").write_text(json.dumps(result,indent=2))
    print(result,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--no-verify",action="store_true")
    a=p.parse_args();replay(a.root,a.out,not a.no_verify)
if __name__=="__main__":main()

