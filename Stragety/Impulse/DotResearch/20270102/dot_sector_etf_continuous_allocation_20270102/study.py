from pathlib import Path
import math,json,hashlib,itertools
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_sector_etf_continuous_allocation_20270102';P=R/'research/dot_sector_etf_actual_daily_source_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
protocol=dict(scope='New fixed sector ETF continuous integer portfolios: six industries and two predeclared three-sector groups (same-date correlation). Actual raw daily 2020–26 six sector and independent benchmark 510300 raw open/close exact1697 vs prior source. Original market breadth previous day. Formation 60 primary and120 sensitivity, rebalance fixed20/40 trading-day clocks offset0/half, start 2021-01-06 with past2020 warmup. Two initial hypothetical capitals20k/50k, no leverage. Arms static equal sector, equal rebalance, top2 prior formation relative momentum, risk-adjusted momentum, absolute-positive top2 with unused seats cash, fixed state map (b20>=.6 and prior HS30020>0 top2 positive; b20<=.4 and prior index20<0 cash; mixed equal per positive trend), simple contrarian, benchmark broad hold and trend, cash. No parameter selection. Next open actual proxy; pressure actual high buy/low sell (conservative full-day not actual fills), integer100, min5/.03% fee plus 5/15bp, 1% prior/current volume normal and .5% pressure, 9.5% prior reference blocked open, exact split shares, declared cash pay date and receivable. Current volume only ex-post fill capacity, no future selection. T+1 sell prior holdings only, no borrow, corporate halt no fabricated quote or sale; previous actual close accounting valuation on official no-trade date, missing mark count. No real account. All accounts run through Dec2026, compare 2021–23, 2024–Aug6, new late, full. Block-paired daily log delta vs same group static and broad simple; family within each setup max-T, do not treat many configurations as independent. Historical proxy only; do not promote until true minute evidence.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=pd.read_csv(P/'adjusted_daily.csv',dtype={'code':str});B=pd.read_csv(O/'benchmark_daily.csv',dtype={'code':str});M=pd.read_csv(D/'dot_etf_expansion_20270102/actions_parsed.csv',dtype={'code':str});MP=M[M.code=='510300'].set_index('date');B['payment']=''
for i,x in B[B.cash>0].iterrows():
 assert x.date in MP.index and abs(x.cash-MP.loc[x.date,'cash'])<1e-10;B.loc[i,'payment']=MP.loc[x.date,'payment']
B['reference']=(B.close.shift(1)-B.cash)/B.split;Q=pd.concat([A,B],ignore_index=True);cal=sorted(B.date.unique());di={d:i for i,d in enumerate(cal)};codes=['512000','512480','512170','512660','512690','512800','510300'];n=len(cal);C={c:i for i,c in enumerate(codes)}
def mat(k):return Q.pivot(index='date',columns='code',values=k).reindex(index=cal,columns=codes).to_numpy()
op=mat('open');cl=mat('close');hi=mat('high');lo=mat('low');volume=mat('volume_lot')*100;amount=mat('amount');ref=mat('reference');px=mat('signal_index');split=mat('split');ca=mat('cash');mark=pd.DataFrame(cl).ffill().to_numpy();assert np.isfinite(mark).all();mark_prev=np.vstack([mark[0],mark[:-1]])
# On ex-day reference incorporates previous close adjustment; after split and cash allocation start NAV marks at reference.
pay={}
for x in Q[Q.cash>0].itertuples():assert isinstance(x.payment,str) and x.payment in di;pay[di[x.date],C[x.code]]=di[x.payment]
B0=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal);b20=B0.b20.to_numpy()
sets={'six':np.arange(6),'A':np.array([0,1,2]),'B':np.array([3,4,5])};start=di['2021-01-06'];end=n-1;arms=['equal_hold','equal_rebalance','mom2','riskmom2','abs_mom2','state_map','contrarian2','broad_hold','broad_trend','cash']
# Cached pre-decision price features, reject any formation window with a gap.
F={}
for h in [20,60,120]:
 ret=np.full((n,7),np.nan);vol=np.full((n,7),np.nan)
 for j in range(h,n):
  ok=np.isfinite(px[j-h:j+1]).all(0);ret[j,ok]=px[j,ok]/px[j-h,ok]-1;vol[j,ok]=np.std(np.diff(np.log(px[j-h:j+1,ok]),axis=0),axis=0)*np.sqrt(252)
 F[h]=(ret,vol)
liq=np.full((n,7),False)
for j in range(19,n):liq[j]=np.isfinite(amount[j-19:j+1]).all(0)&(np.nanmedian(amount[j-19:j+1],axis=0)>=1e8)
def wts(arm,ix,j,h):
 target=np.zeros(7);p=j-1;r,v=F[h];r20=F[20][0][p,6];state='bull' if b20[p]>=.6 and r20>0 else 'bear' if b20[p]<=.4 and r20<0 else 'mixed'
 if arm=='cash':return target,state
 if arm=='broad_hold':target[6]=1;return target,state
 if arm=='broad_trend':
  if not np.isfinite(r[p,6]):return None,state
  target[6]=float(r[p,6]>0);return target,state
 if arm in ['equal_hold','equal_rebalance']:
  target[ix]=1/len(ix);return target,state
 if not np.isfinite(np.r_[r[p,ix],v[p,ix],r20,b20[p]]).all() or not liq[p,ix].all():return None,state
 score=r[p,ix]-r[p,6] if np.isfinite(r[p,6]) else r[p,ix]
 if arm=='riskmom2':score=r[p,ix]/np.maximum(v[p,ix],.01)
 if arm=='contrarian2':score=-score
 if arm=='state_map':
  if state=='bear':return target,state
  if state=='mixed':target[ix[r[p,ix]>0]]=1/len(ix);return target,state
 order=ix[np.argsort(-score,kind='stable')[:2]]
 if arm in ['abs_mom2','state_map']:order=order[r[p,order]>0]
 target[order]=.5;return target,state
rows=[];orders=[];acts=[];checks=[];stats=[];targets=[]
def fee(g,impact):return max(5,g*.0003)+g*impact
for group,ix in sets.items():
 for cap in (20000,50000):
  for h in (60,120):
   for interval in (20,40):
    for clock in (0,interval//2):
     for cost in ('normal','pressure'):
      impact=.0005 if cost=='normal' else .0015;part=.01 if cost=='normal' else .005
      for arm in arms:
       # All benchmark/static duplicates retained explicitly as timing controls, never counted independent.
       key=dict(group=group,capital=cap,formation=h,interval=interval,clock=clock,scenario=cost,arm=arm)
       qty=np.zeros(7,np.int64);cash0=float(cap);due={};prev=float(cap);turn=0.;mincash=cash0;error=0.;nblocked=0;nskip=0;orders0=len(orders);dayrows=[];started=False;nmissing=0
       for j in range(start,end+1):
        oldqty=qty.copy()
        for k in range(7):
         if qty[k]>0 and np.isfinite(ca[j,k]) and ca[j,k]:
          f=qty[k]*ca[j,k];payday=pay[j,k];due[payday]=due.get(payday,0.)+f;acts.append(dict(**key,date=cal[j],code=codes[k],old=int(qty[k]),new=int(qty[k]),cash_div=float(f),payment=cal[payday]))
         if qty[k]>0 and np.isfinite(split[j,k]) and split[j,k]!=1:
          q0=int(qty[k]);qty[k]=int(round(qty[k]*split[j,k]));acts.append(dict(**key,date=cal[j],code=codes[k],old=q0,new=int(qty[k]),cash_div=0.,payment=''))
        cash0+=due.pop(j,0.);beforecash=cash0;beforeqty=qty.copy();due0=sum(due.values());rv=np.where(np.isfinite(ref[j]),ref[j],mark_prev[j]);low=np.where(np.isfinite(lo[j]),lo[j],mark[j]);high=np.where(np.isfinite(hi[j]),hi[j],mark[j]);lowmark=cash0+due0+qty@low;highmark=cash0+due0+qty@high;nav0=cash0+due0+qty@rv
        # Schedule delayed start for offset clock. Missing/unknown signal keeps current holdings, no fallback.
        scheduled=(j-start-clock)>=0 and (j-start-clock)%interval==0
        static=arm in ('equal_hold','broad_hold','cash');reb=scheduled and (not static or not started)
        tod=[];state=''
        if reb:
         w,state=wts(arm,ix,j,h)
         if w is None:nskip+=1
         else:
          started=True;est=np.where(np.isfinite(op[j]),op[j],rv);targ=np.floor(nav0*w/(100*est)).astype(np.int64)*100;targets.append(dict(**key,date=cal[j],state=state,weights=' '.join(f'{x:.3f}' for x in w),nav_pre=nav0))
          sellpx=op[j] if cost=='normal' else lo[j];buypx=op[j] if cost=='normal' else hi[j]
          for k in range(7):
           if qty[k]<=targ[k]:continue
           if not np.isfinite(sellpx[k]) or not np.isfinite(volume[j-1,k]) or not np.isfinite(volume[j,k]) or op[j,k]/rv[k]<.905:nblocked+=1;continue
           q=int(qty[k]) if targ[k]==0 else int(qty[k]-targ[k])//100*100;lim=int(min(volume[j-1,k],volume[j,k])*part);q=q if q<=lim else lim//100*100
           if q<=0:nblocked+=1;continue
           g=q*sellpx[k];f=fee(g,impact);qty[k]-=q;assert q<=beforeqty[k];cash0+=g-f;turn+=g;tod.append((k,-1,q,sellpx[k],f,cash0,lim));lowmark=min(lowmark,cash0+due0+qty@low);highmark=max(highmark,cash0+due0+qty@high)
          for k in range(7):
           if qty[k]>=targ[k]:continue
           if not np.isfinite(buypx[k]) or not np.isfinite(volume[j-1,k]) or not np.isfinite(volume[j,k]) or op[j,k]/rv[k]>1.095:nblocked+=1;continue
           lim=int(min(volume[j-1,k],volume[j,k])*part);budget=min(cash0,max(0.,nav0*w[k]-qty[k]*est[k]));q=min(int(targ[k]-qty[k]),int(budget/(100*buypx[k]))*100,lim//100*100)//100*100
           while q>0 and q*buypx[k]+fee(q*buypx[k],impact)>budget+1e-8:q-=100
           if q<=0:nblocked+=1;continue
           g=q*buypx[k];f=fee(g,impact);qty[k]+=q;cash0-=g+f;turn+=g;tod.append((k,1,q,buypx[k],f,cash0,lim));lowmark=min(lowmark,cash0+due0+qty@low);highmark=max(highmark,cash0+due0+qty@high)
        cc=beforecash;pp=beforeqty.copy()
        for k,side,q,p,f,c1,lim in tod:
         pp[k]+=side*q;cc-=side*q*p+f;error=max(error,abs(cc-c1));assert q<=lim and pp[k]>=0 and cc>=-1e-6 and lo[j,k]<=p<=hi[j,k];orders.append(dict(**key,date=cal[j],code=codes[k],side=side,qty=q,price=p,fee=f,cash_after=c1,capacity=lim))
        error=max(error,abs(cc-cash0),float(np.max(abs(pp-qty))));assert error<1e-5 and cash0>=-1e-6
        nav=cash0+sum(due.values())+qty@mark[j];assert lowmark<=nav+1e-6 and highmark>=nav-1e-6;mincash=min(mincash,cash0);miss=int(((qty>0)&~np.isfinite(cl[j])).sum());nmissing+=miss
        dayrows.append(dict(**key,date=cal[j],nav=float(nav),cash=cash0,due=sum(due.values()),low_envelope=lowmark,high_envelope=highmark,ret=nav/prev-1,missing_mark=miss));prev=nav
       T=pd.DataFrame(dayrows);rows.append(T);checks.append(dict(**key,orders=len(orders)-orders0,ledger_max_error=error,cash_min=mincash,blocked=nblocked,skipped_signal=nskip,missing_mark_days=nmissing,turnover=turn/cap))
       for per,V in [('all',T),('early',T[T.date<'2024-01-01']),('recent',T[(T.date>='2024-01-01')&(T.date<='2026-08-06')]),('late',T[T.date>'2026-08-06'])]:
        a=V.index[0];v=np.r_[cap if a==0 else T.nav.iloc[a-1],V.nav.to_numpy()];d=v/np.maximum.accumulate(v)-1;low=np.r_[v[0],V.low_envelope];high=np.r_[v[0],V.high_envelope]
        stats.append(dict(**key,period=per,days=len(V),annual=(v[-1]/v[0])**(252/len(V))-1,dd=d.min(),intraday_envelope_dd=(low/np.maximum.accumulate(high)-1).min(),end=v[-1]))
print('simulated',len(rows),'accounts',len(orders),'orders',flush=True)
J=pd.concat(rows,ignore_index=True);J.to_csv(O/'daily_paths.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False);pd.DataFrame(acts).to_csv(O/'actions.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False);pd.DataFrame(targets).to_csv(O/'targets.csv',index=False);S=pd.DataFrame(stats);S.to_csv(O/'summary.csv',index=False)
family=[]
for key,T in J.groupby(['group','capital','formation','interval','clock','scenario']):
 W=T.pivot(index='date',columns='arm',values='ret').sort_index();d0=np.log1p(W);arms0=['mom2','riskmom2','abs_mom2','state_map','contrarian2','equal_rebalance'];x=(d0[arms0].to_numpy()-d0.equal_hold.to_numpy()[:,None]);g=np.arange(len(W))//60;nb=len(set(g));mu=x.mean(0);u=np.array([(x[g==b]-mu).sum(0) for b in np.unique(g)]);se=np.sqrt(nb/(nb-1)*(u*u).sum(0))/len(x);rng=np.random.default_rng(20270102);z=rng.choice([-1.,1.],size=(5000,nb))@u/len(x);z=np.divide(z,se,out=np.zeros_like(z),where=se>1e-15);crit=np.quantile(abs(z).max(1),.95)
 for i,arm in enumerate(arms0):
  family.append(dict(group=key[0],capital=key[1],formation=key[2],interval=key[3],clock=key[4],scenario=key[5],arm=arm,annual_log_delta=mu[i]*252,sim_lo=(mu[i]-crit*se[i])*252,sim_hi=(mu[i]+crit*se[i])*252,trim_best3_blocks=(u[:,i]+mu[i]*np.bincount(g)).sum()-np.sort(u[:,i]+mu[i]*np.bincount(g))[-3:].sum()))
F0=pd.DataFrame(family);F0.to_csv(O/'family_tests.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(rows),daily_paths=len(J),orders=len(orders),max_ledger_error=max(x['ledger_max_error'] for x in checks),family_tests=len(F0),positive_sim_ci=int((F0.sim_lo>0).sum()),benchmark_days=len(B)),indent=2))
print(S.query("group=='six' and capital==50000 and formation==60 and interval==20 and scenario=='pressure' and period=='all'")[['clock','arm','annual','dd','intraday_envelope_dd']].round(4).to_string(index=False),flush=True)

