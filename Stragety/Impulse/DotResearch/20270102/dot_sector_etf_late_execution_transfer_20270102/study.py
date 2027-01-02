from pathlib import Path
import json,hashlib,math
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_sector_etf_late_execution_transfer_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_sector_etf_late_intraday_source_20270102';Q=R/'research/dot_sector_etf_local_shock_state_20270102';D=R/'research/dot_sector_etf_actual_daily_source_20270102';B=R/'research/dot_sector_etf_continuous_allocation_20270102'
protocol=dict(scope='All frozen 306 local sector/repair/leadership/broad state and control paths on fixed daily decision clocks whose entry and scheduled exit fall inside late real Sina source for the same scale, no selection by outcome. 5m and15m distinct, actual complete independent daily OHLC/volume/amount audits, 40/117 common good dates; missing/inadequate quality target no buy, unresolved held marks/blocked exits explicitly flagged, no replacing targets. Separate independent reset 20k/50k accounts, no original pulse funds claim. Two fixed intraday observation clocks10:00 and10:30, normal next actual bar and up to4 bars; joint one extra bar delay, same window later. Buy high only if <= preceding observed close×1.01 and not near true reference 9.5% limit; sell low only if >= preceding close×.99 and not near lower limit. Current+previous bar min volume1% normal/.5% joint, integer100, min5 or .03% commission plus5/15bp impact, no same-day sale new units, no stamp ETF. Sell retry scheduled exit and next up to3 trading days; unresolved cash/held distinction. Entire acquired position actual bar close marks for marked drawdown, full held-day quality required for clean exact risk. This is actual bar-based conservative fill simulation, not broker realized or 1m. 15m longer interval not false 5m. Compare same date/capital/time original daily proxy and actual strategy and equal sector/broad/cash controls, block by date, no parameter fitting.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
raw=pd.read_csv(P/'intraday.csv',dtype={'code':str});qa=pd.read_csv(P/'daily_audit.csv',dtype={'code':str});X=pd.read_csv(Q/'paths.csv',dtype={'target':str}).query("scope=='unrestricted' and cost=='pressure'").copy()
N=pd.read_csv(D/'adjusted_daily.csv',dtype={'code':str});N=N[['date','code','reference','split','cash']];M=pd.read_csv(B/'benchmark_daily.csv',dtype={'code':str});M['reference']=(M.close.shift(1)-M.cash)/M.split;M=M[['date','code','reference','split','cash']];N=pd.concat([N,M]);refs=N.set_index(['date','code']).reference.to_dict();assert not (N[(N.date>='2026-07-06')&(N.date<='2026-12-31')].split!=1).any() and not N[(N.date>='2026-07-06')&(N.date<='2026-12-31')].cash.any()
codes=['512000','512480','512170','512660','512690','512800','510300'];ci={c:i for i,c in enumerate(codes)};sets={'six':np.arange(6),'A':np.array([0,1,2]),'B':np.array([3,4,5])};cal=sorted(raw.date.unique());di={d:i for i,d in enumerate(cal)};mat={};gmap={};times={}
for scale in (5,15):
 W=raw[raw.scale==scale];times[scale]=sorted(W.time.unique());assert len(times[scale])==240//scale
 for d,T in W.groupby('date'):
  cube=np.full((len(times[scale]),7,5),np.nan);quality=np.zeros(7,bool)
  for c,V in T.groupby('code'):
   v=V.set_index('time').reindex(times[scale]);cube[:,ci[c],:]=v[['open','high','low','close','volume']].to_numpy();quality[ci[c]]=bool(V.quality.all() and len(V)==len(times[scale]))
  mat[scale,d]=cube;gmap[scale,d]=quality
# frozen paths whose dates exist in source; all target arms retained, including cash.
rows=[];orders=[];ledger=[];not_run=[]
def fee(g,im):return max(5.,g*.0003)+g*im
for scale in (5,15):
 avail=sorted(d for s,d in mat if s==scale);first,last=avail[0],avail[-1];nb=len(times[scale])
 for a in X[(X.entry>=first)&(X.exit<=last)].itertuples():
  if a.entry not in di or a.exit not in di:continue
  if a.target=='equal_sector':ix=sets[a.group]
  elif a.target=='cash':ix=np.array([],int)
  else:ix=np.array([ci[a.target]],int)
  e,t=di[a.entry],di[a.exit]
  for cap in (20000,50000):
   for time0 in ('10:00:00','10:30:00'):
    q0=times[scale].index(time0)
    for cost in ('normal','joint'):
     key=dict(scale=scale,group=a.group,date=a.date,entry=a.entry,scheduled_exit=a.exit,h=a.h,clock=a.clock,arm=a.arm,target=a.target,capital=cap,time=time0,scenario=cost,state=a.state)
     cash=float(cap);qty=np.zeros(7,np.int64);budget=np.zeros(7);budget[ix]=cap/max(1,len(ix));buycost=np.zeros(7);im=.0005 if cost=='normal' else .0015;part=.01 if cost=='normal' else .005;lag=0 if cost=='normal' else 1;marks=[float(cap)];full_quality=True;remaining=0;fills=0;blocked=0;exitday=a.exit;od0=len(orders);error=0.
     lastmarks=np.zeros(7);prevday=e-1
     # Position can remain beyond requested exit up to three days if actual sell blocked; no assumed price.
     for j in range(e,min(t+3,di[last])+1):
      d=cal[j];M0=mat.get((scale,d));Q0=gmap.get((scale,d),np.zeros(7,bool))
      if M0 is None:
       if qty.any():full_quality=False
       if j>=t and not qty.any():exitday=d;break
       continue
      held=qty>0
      if (held&~Q0).any():full_quality=False
      for b in range(nb):
       # Buy only first day. Sell only exit day or later, T+1 guaranteed h>=5.
       if j==e and q0+1+lag<=b<=min(nb-1,q0+4+lag):
        for k in ix:
         if not Q0[k]:blocked+=1;continue
         p=M0[b,k,1];prev=M0[b-1,k,3];r=refs.get((d,codes[k]),np.nan);v=M0[b,k,4];v0=M0[b-1,k,4]
         if not np.isfinite([p,prev,r,v,v0]).all() or min(p,prev,r)<=0 or p>prev*1.01+1e-8 or p/r>=1.095:blocked+=1;continue
         bgt=min(cash,budget[k]-buycost[k]);lim=int(min(v,v0)*part)//100*100;q=min(int(bgt/(100*p))*100,lim)
         while q>0 and q*p+fee(q*p,im)>bgt+1e-8:q-=100
         if q<=0:continue
         f=fee(q*p,im);g=q*p+f;cash-=g;qty[k]+=q;buycost[k]+=g;fills+=1;orders.append(dict(**key,day=d,bar=times[scale][b],code=codes[k],side=1,qty=q,price=p,fee=f,cash_after=cash,capacity=lim))
       if j>=t and q0+1+lag<=b<=min(nb-1,q0+4+lag):
        for k in np.flatnonzero(qty>0):
         if not Q0[k]:blocked+=1;continue
         p=M0[b,k,2];prev=M0[b-1,k,3];r=refs.get((d,codes[k]),np.nan);v=M0[b,k,4];v0=M0[b-1,k,4]
         if not np.isfinite([p,prev,r,v,v0]).all() or min(p,prev,r)<=0 or p<prev*.99-1e-8 or p/r<=.905:blocked+=1;continue
         lim=int(min(v,v0)*part)//100*100;q=min(int(qty[k]),lim)
         if q<=0:continue
         f=fee(q*p,im);cash+=q*p-f;qty[k]-=q;fills+=1;orders.append(dict(**key,day=d,bar=times[scale][b],code=codes[k],side=-1,qty=q,price=p,fee=f,cash_after=cash,capacity=lim))
       for k in np.flatnonzero(qty>0):
        z=M0[b,k,3]
        if np.isfinite(z) and z>0:lastmarks[k]=z
        else:full_quality=False
       nav=cash+float(qty@lastmarks);marks.append(nav)
       assert cash>=-1e-6 and (qty>=0).all()
      if j>=t and not qty.any():exitday=d;break
     # Independent order-only ledger, no action within common late dates.
     p0=np.zeros(7,np.int64);cash0=float(cap);buyseats=set()
     for z in orders[od0:]:
      k=ci[z['code']];cash0-=z['side']*z['qty']*z['price']+z['fee'];p0[k]+=z['side']*z['qty'];assert p0[k]>=0 and z['qty']<=z['capacity'];error=max(error,abs(cash0-z['cash_after']))
      if z['side']==1:buyseats.add(k)
      else:assert z['day']>a.entry
     error=max(error,abs(cash0-cash),float(np.max(abs(p0-qty))));assert error<1e-7
     v=np.array(marks);settled=not qty.any();ret=(cash/cap-1) if settled else np.nan
     rows.append(dict(**key,actual_exit=exitday,settled=settled,all_held_quality=full_quality,firstseats=len(buyseats),fills=fills,blocked=blocked,ret=ret,marked_ret=v[-1]/cap-1,marked_dd=(v/np.maximum.accumulate(v)-1).min(),daily_proxy=a.net,ledger_error=error,remaining=int(qty.sum())))
T=pd.DataFrame(rows);T.to_csv(O/'rounds.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False)
out=[]
for key,W in T.groupby(['scale','group','h','clock','capital','time','scenario','arm']):
 S=W[W.settled&W.all_held_quality];out.append(dict(scale=key[0],group=key[1],h=key[2],clock=key[3],capital=key[4],time=key[5],scenario=key[6],arm=key[7],dates=len(W),clean=len(S),settled=W.settled.sum(),active=(S.firstseats>0).sum(),ret=S.ret.mean(),daily_proxy=S.daily_proxy.mean(),delta=(S.ret-S.daily_proxy).mean(),mean_dd=S.marked_dd.mean(),no_fills=(S.firstseats==0).sum()))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False)
Z=T[T.settled&T.all_held_quality];K=['scale','group','date','h','clock','capital','time','scenario'];base=Z[Z.arm=='equal'][K+['ret','marked_dd']].rename(columns={'ret':'equal_ret','marked_dd':'equal_dd'});V=Z.merge(base,on=K);V['delta']=V.ret-V.equal_ret;V.to_csv(O/'same_date_equal_pairs.csv',index=False)
# Avoid inventing 5m vs15m equivalence; overlap same frozen date, time and cap/scenario.
keys=['group','date','h','clock','capital','time','scenario','arm'];W=Z[Z.scale==5].merge(Z[Z.scale==15],on=keys,suffixes=('_5m','_15m'));W['delta_resolution']=W.ret_5m-W.ret_15m;W.to_csv(O/'cross_scale_pairs.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(T),settled=int(T.settled.sum()),clean=int((T.settled&T.all_held_quality).sum()),orders=len(orders),max_ledger_error=T.ledger_error.max(),distinct_dates=T.groupby('scale').date.nunique().to_dict(),cross_scale_paths=len(W)),indent=2));print((O/'result.json').read_text());print(U.query("group=='six' and capital==50000 and time=='10:00:00' and scenario=='joint' and h==12 and arm in ['state_policy','confirmed_repair','leadership','equal','ha300']")[['scale','clock','arm','dates','clean','active','ret','daily_proxy','mean_dd']].round(5).to_string(index=False),flush=True)

