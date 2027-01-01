from pathlib import Path
import pandas as pd,numpy as np,hashlib,json,sys,math
from collections import defaultdict
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_quarterly_value_state_exit_20270102';PRIOR=R/'dot_quarterly_value_minute_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
loc={};groups={}
for g,p,n in folders:
 f=R/p;au=pd.read_csv(f/'audit.csv',dtype={'code':str});codes=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(codes)==n and not set(codes)&set(loc)
 groups[g]=codes;loc.update({c:f for c in codes})
assert len(loc)==972;loc['510300']=R/'v64/data'
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);assert len(days)==1598
start=days.searchsorted('2021-01-01')
O=OUT
P=pd.read_csv(PRIOR/'plans.csv');N=json.loads((PRIOR/'plan_done.json').read_text())['needed'];P=P[P.h==40].copy()
input_hash={}
for n in ['plans.csv','plan_done.json','minute_window.npz','day_status.npz','actions.json','minute_input_manifest.json']:
 p=PRIOR/n;h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 input_hash[n]=dict(sha256=h.hexdigest(),bytes=p.stat().st_size)
(O/'input_hashes.json').write_text(json.dumps(input_hash,indent=2))
# Release wide inputs before loading minute data (only a 12-column execution slice + daily closing marks).
for name in ['rawopen','rawclose','pre','ho','hc','amt','ok','known','limit','vol','liq','eligible','buy','sell','labels','D','logret','r20','r5','ns','status','dead','T','F','cap','V','turn','turn20','VV','X','Q','book','cf','rep','score','by','cy','ind']:
 globals().pop(name,None)
cache=PRIOR/'minute_window.npz';assert cache.exists()
Z=np.load(cache);assert list(Z['codes'])==list(N);prices=Z['prices'];volumes=Z['volumes'];cl=Z['close'];refs=Z['ref'];CI={c:i for i,c in enumerate(N)};et=CI['510300']
A=json.loads((PRIOR/'actions.json').read_text());acts={CI[c]:{int(x['j']):x for x in z} for c,z in A.items()}
F=np.load(PRIOR/'day_status.npz');st=np.full((len(days),len(N)),2,np.int8);de=np.zeros_like(st,bool)
for i,c in enumerate(F['codes']):st[:,CI[str(c)]]=F['st'][:,i];de[:,CI[str(c)]]=F['dead'][:,i]
st[:,et]=0
plan={(v.group,v.h,v.clock,int(v.entry)):(v.state,{k:[CI[c] for c in getattr(v,k).split()] for k in ['value','lowvol']}) for v in P.itertuples()}
def fee(x,stock,sell):return max(5.,x*.0003)+(x*.001 if stock and sell else 0.)
MS=pd.read_csv(O/'daily_state.csv');assert list(MS.date)==list(days.strftime('%Y-%m-%d'));bear=MS.state.to_numpy()=='bear'
def sim(g,h,clock,capital,slip,policy,participation,exit_policy):
 cash=float(capital);pos={};recv=[];res=[];cnt=defaultdict(float);nplan=0;trades=[]
 for j in range(start,len(days)):
  # Corporate actions are processed at the start of the ex-right trading session; payments only on known payment date.
  for k,z in list(pos.items()):
   if de[j,k]:cnt['writeoff']+=1;del pos[k];continue
   ac=acts[k].get(j)
   if ac:
    qty=z['qty'];dv=qty*ac['cash']*(1 if k==et else .8)
    if dv>0:recv.append((ac['pay'],dv));cnt['dividend']+=dv
    new=qty*ac['split'];z['qty']=int(math.floor(new+1e-7));cnt['split_fraction']+=new-z['qty'];cnt['corp_events']+=1
    if z['qty']<=0:del pos[k]
  remain=[]
  for pay,dv in recv:
   if pay<=j:cash+=dv;cnt['paid']+=dv
   else:remain.append((pay,dv))
  recv=remain
  early_exit=(exit_policy=='bear1' and j>=1 and bear[j-1]) or (exit_policy=='bear2' and j>=2 and bear[j-1] and bear[j-2])
  if early_exit:
   for k,z in pos.items():
    if j>z['born'] and j<z['due']:
     z['due']=j;cnt['state_exit_requests']+=1
  signal=plan.get((g,h,clock,j));wanted=[];budget={}
  if signal:
   state,picks=signal
   if state!='bear' or policy in ['value','lowvol','etf']:
    wanted=[et] if policy in ['etf','nonbear_etf'] else picks['value' if policy in ['value','nonbear_value'] else 'lowvol'];nplan+=len(wanted)
    if pos:cnt['carry_rounds']+=1
    seat=cash/len(wanted);budget={k:seat for k in wanted if k not in pos}
  bought={k:0 for k in wanted}
  for m in (range(1,61) if wanted or any(j>=z['due'] for z in pos.values()) else ()):
   # Priority exits first, actual next-minute observed capacity. No future volume used to rank or plan orders.
   for k,z in list(pos.items()):
    if j<z['due']:continue
    limit=.047 if st[j,k]!=0 else .093
    prev=float(prices[j,k,m-1]);now=float(prices[j,k,m]);ref=float(refs[j,k]);vv=min(volumes[j,k,m-1],volumes[j,k,m])*participation
    if min(prev,now)/ref-1<=-limit or max(prev,now)/ref-1>=limit:continue
    qty=z['qty'] if vv>=z['qty'] else min(z['qty'],int(vv//100*100))
    if qty<=0:continue
    gross=qty*now*(1-slip);f=fee(gross,k!=et,True)
    if gross<=f:continue
    cash+=gross-f;cnt['sell_orders']+=1;cnt['fees']+=f;cnt['turnover']+=gross;z['qty']-=qty;cnt['sell_shares']+=qty
    if z['qty']==0:del pos[k];cnt['closed']+=1
   for k in wanted:
    if k not in budget or budget[k]<=5 or st[j,k]!=0 or (k in pos and pos[k]['born']!=j):continue
    prev=float(prices[j,k,m-1]);now=float(prices[j,k,m]);ref=float(refs[j,k]);vv=min(volumes[j,k,m-1],volumes[j,k,m])*participation
    if min(prev,now)/ref-1<=-.093 or max(prev,now)/ref-1>=.093:continue
    maxb=min(budget[k],cash);qty=min(int(vv//100*100),int(max(0,maxb-5)/(now*(1+slip))//100*100))
    while qty>0:
     gross=qty*now*(1+slip);f=fee(gross,k!=et,False)
     if gross+f<=maxb+1e-8:break
     qty-=100
    if qty<=0:continue
    cash-=gross+f;budget[k]-=gross+f;bought[k]+=qty;assert cash>=-1e-7
    cnt['buy_orders']+=1;cnt['fees']+=f;cnt['turnover']+=gross;cnt['buy_shares']+=qty
    if k in pos:pos[k]['qty']+=qty
    else:pos[k]=dict(qty=qty,born=j,due=j+h);cnt['opened']+=1
  if wanted:
   cnt['budget_planned']+=seat*len(wanted);cnt['budget_used']+=sum(seat-budget.get(k,seat) for k in wanted);cnt['filled_95pct_seats']+=sum(seat>0 and seat-budget.get(k,seat)>=.95*seat for k in wanted)
  cnt['filled_seats']+=sum(x>0 for x in bought.values());cnt['unfilled_seats']+=sum(x==0 for x in bought.values());cnt['blocked_exit_days']+=sum(j>=z['due'] for z in pos.values())
  val=sum(z['qty']*float(cl[j,k]) for k,z in pos.items());rv=sum(x[1] for x in recv);res.append(dict(date=str(days[j].date()),nav=cash+val+rv,cash=cash,receivable=rv,held=len(pos)))
 cnt.update(planned=nplan,open_end=len(pos),due_end=sum(z['due']<=len(days)-1 for z in pos.values()),receivable_end=sum(x[1] for x in recv))
 return pd.DataFrame(res),dict(cnt)
rows=[];trades=[];curves=[]
for g in groups:
 for h in [40]:
  for clock in [0,20]:
   for capital in [50000,100000]:
    for participation in [.01,.005]:
     slip=.002
     for xp in ['fixed','bear1','bear2']:
      for pol in ['nonbear_value','nonbear_lowvol','nonbear_etf']:
       Q,X=sim(g,h,clock,capital,slip,pol,participation,xp);X.update(group=g,h=h,clock=clock,capital=capital,slip=slip,policy=pol,participation=participation,exit_policy=xp);trades.append(X)
       Q['group']=g;Q['h']=h;Q['clock']=clock;Q['capital']=capital;Q['slip']=slip;Q['policy']=pol;Q['participation']=participation;Q['exit_policy']=xp;curves.append(Q)
       rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1
       for per,m in [('early',Q.date<'2024-01-01'),('recent',Q.date>='2024-01-01'),('all',np.ones(len(Q),bool))]:
        rv=rr[m].to_numpy();eq=np.r_[1,np.cumprod(1+rv)];rows.append(dict(group=g,h=h,clock=clock,capital=capital,slip=slip,policy=pol,participation=participation,exit_policy=xp,period=per,days=len(rv),total=eq[-1]-1,annual=eq[-1]**(252/len(rv))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),cash_mean=(Q.cash[m]/Q.nav[m]).mean()))
 print('accounts done',g,flush=True)
S=pd.DataFrame(rows);T=pd.DataFrame(trades).fillna(0);S.to_csv(O/'summary.csv',index=False);T.to_csv(O/'trades_summary.csv',index=False);pd.concat(curves,ignore_index=True).to_csv(O/'curves.csv',index=False)
U=S.groupby(['h','clock','capital','slip','participation','policy','exit_policy','period']).agg(total=('total','mean'),annual=('annual','mean'),dd=('dd','mean'),worst_ann=('annual','min'),cash=('cash_mean','mean')).reset_index();U.to_csv(O/'aggregate.csv',index=False)
print(U.query("slip==0.002")[['h','capital','clock','participation','policy','exit_policy','period','total','annual','dd','worst_ann','cash']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(T.groupby(['h','capital','slip','participation','policy','exit_policy'])[['planned','filled_seats','unfilled_seats','buy_orders','sell_orders','blocked_exit_days','open_end','corp_events','dividend','paid']].sum().to_string())
(O/'result.json').write_text(json.dumps(dict(accounts=len(T),days=int(len(days)-start),minutes_per_window=60,last=str(days[-1].date()),sources=len(N)),indent=2))
