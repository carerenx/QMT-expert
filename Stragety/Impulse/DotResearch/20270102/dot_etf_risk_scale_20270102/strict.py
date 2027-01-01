from pathlib import Path
import sys, json, math, numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_risk_scale_20270102';SRC=R/'dot_etf_expansion_20270102'
# Reconstruct canonical fund state and normalized signals; no future signal information.
s=(SRC/'study.py').read_text(encoding='utf8').split("rows=[];events=[];locks={}")[0]
exec(compile(s,'verified_reader','exec'),globals());O=R/'dot_etf_risk_scale_20270102'
for c,F in fund.items():F['sigma']=np.log(F.close).diff().rolling(20,min_periods=20).std().shift(1)
s0=float(fund['510300'].loc[:'2020-12-31','sigma'].median())
events=pd.read_csv(O/'events.csv',dtype={'codes':str});E=events[(events['mode']=='jump')&(events.state=='local')&(events.scope=='cash')].sort_values('date');assert len(E)==59
# Globally common actual day calendar through 2026-08-20.
dates=pd.DatetimeIndex(sorted(set.intersection(*(set(z.index) for z in fund.values()))));idx={d.strftime('%Y-%m-%d'):i for i,d in enumerate(dates)}
AC=pd.read_csv(SRC/'actions_effective.csv',dtype={'code':str}); AP=pd.read_csv(SRC/'actions_parsed.csv',dtype={'code':str})
bars={}; references={}; vol={}; acts={}
for c in codes:
 T=pq.ParquetFile(SRC/(c+'.parquet')).read(columns=['timestamp','open','high','low','close','volume']).to_pandas();T=T[T.timestamp.dt.normalize().isin(dates)]
 assert len(T)==len(dates)*241
 B=T.iloc[:,1:5].to_numpy().reshape(len(dates),241,4);V=T.volume.to_numpy().reshape(len(dates),241);bars[c]=B;vol[c]=V
 a=AC[AC.code==c];ca=np.zeros(len(dates));sp=np.ones(len(dates));acts[c]={}
 for x in a.itertuples():
  if x.effective not in idx:continue
  j=idx[x.effective];ca[j]=x.cash;sp[j]=x.split
  pay=AP[(AP.code==c)&(AP.date==x.reported)].payment.iloc[0]
  acts[c][j]=(x.cash,x.split,pay)
 references[c]=(np.r_[B[0,-1,3],B[:-1,-1,3]]-ca)/sp
limit={c:(.20 if c in ['159915','588000'] else .10) for c in codes}
fills=[];paths=[]; navrows=[]
def round_sim(ev,arm,pressure,priority,run):
 day=idx[ev.date];end=day+3;hold={};orders=0;fees=0.;cash=50000.;receivable={};peak=50000.;dd=0.;bought=0.;sold=0.;fee_buy=0.;fee_sell=0.;blocked=0;first=0;stop=end;reason='fixed';last=day
 target=ev.codes.split();w=list(map(float,ev.weights.split()))
 if arm=='equal':w=[1/len(target)]*len(target)
 if arm=='base':target=['510300'];w=[1.]
 if arm=='other':
  available=[]
  for c in codes:
   v=fund[c].loc[pd.Timestamp(ev.date)];d=v.r10<-.04*v.sigma/s0;j=v.r3>.025*v.sigma/s0 and not d
   if bool(v.tradable) and not j:available.append(c)
  target=available
  if not target:return None
  w=[1/len(target)]*len(target)
 for c in target:hold[c]=0
 alloc=dict(zip(target,[50000*x for x in w]));spent={c:0. for c in target}
 for i in range(day,min(day+10,len(dates))):
  last=i;ds=dates[i].strftime('%Y-%m-%d')
  if i>day and priority and ds in states.index and not bool(states.loc[ds,'eligible']) and i<stop:stop=i;reason='pulse_priority'
  # Corporate action prior holdings only. Preserve receivables; payment occurs before trading that date.
  for c in target:
   if hold[c] and i in acts[c]:
    ca,sp,pay=acts[c][i]
    if ca:receivable[pay]=receivable.get(pay,0)+hold[c]*ca
    if sp!=1:
     # Manager share conversion rounding up; fractional share not traded as regular lot until sale.
     hold[c]=int(math.ceil(hold[c]*sp-1e-10))
  for k in list(receivable):
   if k<=ds:cash+=receivable.pop(k)
  is_buy=i==day;is_sell=i>=stop and i>day;begin=(41 if is_buy else 40)+(3 if pressure else 0)
  for m in range(241):
   if (is_buy or is_sell) and begin<=m<=begin+10:
    for c in target:
     B=bars[c][i,m];prev=vol[c][i,m-1];vv=vol[c][i,m];cap=int(min(prev,vv)*.01//100)*100
     if cap<=0 or vv<=0:continue
     ref=references[c][i];limit_px=round(ref*(1+limit[c]),3) if is_buy else round(ref*(1-limit[c]),3)
     base=B[1] if pressure and is_buy else B[2] if pressure else B[3]
     slip=.001 if pressure else .0005
     p=math.ceil(base*(1+slip)*1000-1e-9)/1000 if is_buy else math.floor(base*(1-slip)*1000+1e-9)/1000
     if p<=0 or (is_buy and p>=limit_px) or (is_sell and p<=limit_px):continue
     if is_buy:
      avail=min(cash,alloc[c]-spent[c]);q=min(cap,int(max(0,avail-5)/(p*1.0003)//100)*100)
      if q<100:continue
      fee=max(5,q*p*.0003)
      while q>0 and q*p+fee>avail+1e-9:q-=100;fee=max(5,q*p*.0003)
      if q<=0:continue
      cash-=q*p+fee;spent[c]+=q*p+fee;hold[c]+=q;bought+=q*p;fee_buy+=fee
     else:
      q=min(cap,hold[c])
      if q<hold[c]:q=q//100*100
      if q<=0:continue
      fee=max(5,q*p*.0003);cash+=q*p-fee;hold[c]-=q;sold+=q*p;fee_sell+=fee
     fees+=fee;orders+=1
     assert cash>=-1e-6 and hold[c]>=0 and q<=cap
     fills.append(dict(run=run,date=ds,minute=m,code=c,side='buy' if is_buy else 'sell',qty=q,price=p,fee=fee,cap=cap,cash=cash,held=hold[c]))
   nav=cash+sum(receivable.values())+sum(hold[c]*bars[c][i,m,3] for c in target)
   peak=max(peak,nav);dd=min(dd,nav/peak-1)
  navrows.append(dict(run=run,date=ds,nav=nav,cash=cash,due=sum(receivable.values()),qty=sum(hold.values())))
  if is_buy:first=sum(hold[c]>0 for c in target)
  if is_sell and sum(hold.values())>0:blocked+=1
  if i>=stop and sum(hold.values())==0 and not receivable:break
 settled=(sum(hold.values())==0 and not receivable and last>=stop);value=cash if settled else nav
 return dict(run=run,date=ev.date,arm=arm,pressure=pressure,priority=priority,planned_seats=len(target),filled_seats=first,buy=bought,sell=sold,fees=fees,orders=orders,end=dates[last].strftime('%Y-%m-%d'),reason=reason,blocked=blocked,settled=settled,ret=value/50000-1,dd=dd,unfilled=sum(hold.values()),due=sum(receivable.values()))
for pressure in [False,True]:
 for priority in [False,True]:
  for arm in ['risk','equal','base','other']:
   previous=''
   for ev in E.itertuples():
    if previous and ev.date<=previous:
     paths.append(dict(run=f'{arm}/{pressure}/{priority}/{ev.date}',date=ev.date,arm=arm,pressure=pressure,priority=priority,settled=False,reason='prior_cash_unsettled'));continue
    run=f'{arm}/{pressure}/{priority}/{ev.date}';row=round_sim(ev,arm,pressure,priority,run)
    if row is not None:paths.append(row);previous=row['end']
print('ran',len(paths),'fills',len(fills),flush=True)
P=pd.DataFrame(paths);P.to_csv(O/'strict_paths.csv',index=False);pd.DataFrame(fills).to_csv(O/'strict_fills.csv',index=False);pd.DataFrame(navrows).to_csv(O/'strict_nav.csv',index=False)
out=[];pairs=[]
for (pressure,priority),Q in P.groupby(['pressure','priority']):
 for per,V in [('early',Q[Q.date<'2024-01-01']),('recent',Q[Q.date>='2024-01-01']),('all',Q)]:
  W=V[V.settled];pivot=W.pivot(index='date',columns='arm',values='ret').dropna()
  for arm,Z in V.groupby('arm'):
   T=Z[Z.settled];rr=T.ret
   out.append(dict(period=per,pressure=pressure,priority=priority,arm=arm,n=len(Z),settled=len(T),full=int((T.filled_seats==T.planned_seats).sum()),invested=T.buy.mean()/50000 if len(T) else np.nan,ret=rr.mean(),trim3=np.sort(rr)[:-3].mean() if len(rr)>3 else np.nan,mean_dd=T.dd.mean(),worst_dd=T.dd.min(),priority_exits=int((T.reason=='pulse_priority').sum()),blocked=int(T.blocked.sum())))
  if not pivot.empty:
   for arm in ['risk','equal']:
    for b in ['base','other']:
     d=pivot[arm]-pivot[b];pairs.append(dict(period=per,pressure=pressure,priority=priority,arm=arm,baseline=b,n=len(d),alpha=d.mean(),trim3=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,positive=int((d>0).sum())))
pd.DataFrame(out).to_csv(O/'strict_summary.csv',index=False);pd.DataFrame(pairs).to_csv(O/'strict_pairs.csv',index=False);print(pd.DataFrame(out).query("arm=='risk'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(pairs).query("arm=='risk'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
