from pathlib import Path
import pandas as pd,numpy as np,hashlib,json,sys,math
from collections import defaultdict
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_quarterly_value_minute_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
loc={};groups={}
for g,p,n in folders:
 f=R/p;au=pd.read_csv(f/'audit.csv',dtype={'code':str});codes=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(codes)==n and not set(codes)&set(loc)
 groups[g]=codes;loc.update({c:f for c in codes})
assert len(loc)==972;loc['510300']=R/'v64/data'
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);assert len(days)==1598
start=days.searchsorted('2021-01-01')
O=OUT
if not (O/'plan_done.json').exists():
 exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
 assert d[:len(days)].equals(days)
 match={c[3:]:i for i,c in enumerate(C) if c[3:] in loc and c[3:]!='510300'}
 overlap=set(match);assert len(overlap)==830
 peer=np.array([c[3:] not in overlap for c in C]);assert peer.sum()==3592
 X=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(X['codes'])==C and list(X['dates'])==list(d.strftime('%Y-%m-%d'))
 T=X['total'];cap=rawclose*T
 F=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');assert list(F['codes'])==C and list(F['dates'])==list(d.strftime('%Y-%m-%d'))
 rep=F['report'];book=F['FN271'];cf=F['FN307']
 I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
 ind=np.array([I.get(c[3:],'unknown') for c in C]);validind=~np.isin(ind,['unknown','66','67','68','69'])
 r20=(pd.DataFrame(hc)/pd.DataFrame(hc).shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
 plans=[];needed={'510300'}
 for h in [20,40]:
  for clock in [0,h//2]:
   for j in range(start+clock,len(days)-1,h+1):
    p=eligible[j]&peer&np.isfinite(r20[j]);e=er20.iloc[j];assert p.sum()>300
    bb=float((r20[j,p]>0).mean());st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    m=eligible[j]&validind&(rep[j]>0)&np.isfinite(book[j])&np.isfinite(cf[j])&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(r20[j])
    by=book[j]/cap[j];cy=cf[j]/cap[j];score=np.full(len(C),np.nan)
    for sec in np.unique(ind[m]):
     x=m&(ind==sec);a=np.flatnonzero(x&peer);z=np.flatnonzero(x&~peer)
     if len(a)<10 or len(z)==0:continue
     score[z]=(np.searchsorted(np.sort(by[a]),by[z],side='right')/len(a)+np.searchsorted(np.sort(cy[a]),cy[z],side='right')/len(a))/2
    for g,codes in groups.items():
     valid=[c for c in codes if c in match and np.isfinite(score[match[c]])]
     if len(valid)<10:continue
     bins=np.array_split(sorted(valid,key=lambda c:(cap[j,match[c]],c)),5)
     value=[sorted(a,key=lambda c:(-score[match[c]],c))[0] for a in bins]
     lowvol=[sorted(a,key=lambda c:(vol[j,match[c]],c))[0] for a in bins]
     needed.update(value+lowvol)
     plans.append(dict(group=g,h=h,clock=clock,signal=str(days[j].date()),entry=j+1,due=j+1+h,state=st,value=' '.join(value),lowvol=' '.join(lowvol),target_n=len(valid),peer_n=int(p.sum()),breadth=bb,etf20=e,value_rank=float(np.mean([score[match[c]] for c in value]))))
 P=pd.DataFrame(plans);P.to_csv(O/'plans.csv',index=False)
 # Extract listing and ST status (public day metadata) only, never use same-day closing eligibility to issue order.
 N=sorted(needed);stock=[c for c in N if c!='510300'];status=[];dead=[]
 for e in sorted(meta['files'],key=lambda x:x['path']):
  Q=pq.read_table(SRC/Path(e['path']).name,columns=['date','instrument','is_st','list_state']).to_pandas().sort_values(['date','instrument'])
  n=len(Q)//len(C);ind=[match[c] for c in stock]
  st=Q.is_st.to_numpy().reshape(n,len(C))[:,ind];ls=Q.list_state.to_numpy().reshape(n,len(C))[:,ind]
  status.append(np.where(ls=='LISTED',np.where(st=='0',0,np.where(st=='1',1,2)),2).astype(np.int8));dead.append(ls=='DELISTED');del Q
 np.savez_compressed(O/'day_status.npz',codes=np.array(stock),st=np.concatenate(status)[:len(days)],dead=np.concatenate(dead)[:len(days)])
 (O/'plan_done.json').write_text(json.dumps(dict(plans=len(P),needed=N,overlap=len(overlap),independent_peer=int(peer.sum()),mapped_minute=len(match),share_lag_days=120,external_industry_rank=True),indent=2),encoding='utf8')
 print('planned',len(P),'selected securities',len(N),flush=True)
else:
 P=pd.read_csv(O/'plans.csv');N=json.loads((O/'plan_done.json').read_text())['needed']
# Release wide inputs before loading minute data (only a 12-column execution slice + daily closing marks).
for name in ['rawopen','rawclose','pre','ho','hc','amt','ok','known','limit','vol','liq','eligible','buy','sell','labels','D','logret','r20','r5','ns','status','dead','T','F','cap','V','turn','turn20','VV','X','Q','book','cf','rep','score','by','cy','ind']:
 globals().pop(name,None)
cache=O/'minute_window.npz'
if not cache.exists():
 expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit='m');Q1=[];V1=[];C1=[];REF=[];actions={};hashes={}
 for ii,c in enumerate(N):
  f=loc[c];p=f/(c+'.pq');t=pq.ParquetFile(p).read(columns=['timestamp','close','volume']);assert pd.DatetimeIndex(t['timestamp'].to_numpy()).equals(expected),c
  pp=t['close'].to_numpy().reshape(-1,241);vv=t['volume'].to_numpy().reshape(-1,241)
  if c!='510300':pp=np.round(pp,2)
  assert np.isfinite(pp).all() and (pp>0).all() and np.isfinite(vv).all() and (vv>=0).all(),c
  ac=pd.read_csv(f/'actions.csv',dtype={'code':str});ac=ac[ac.code==c];cash=np.zeros(len(days));split=np.ones(len(days));act=[]
  for z in ac.itertuples():
   j=days.get_loc(pd.Timestamp(z.date));ca=float(z.cash);sp=float(z.split);cash[j]=ca;split[j]=sp
   payment=pd.to_datetime(z.payment,errors='coerce');pay=len(days)+1 if pd.isna(payment) else int(days.searchsorted(payment))
   act.append(dict(j=int(j),cash=ca,split=sp,pay=pay))
  close=pp[:,-1];ref=(np.r_[close[0],close[:-1]]-cash)/split
  for k,dd,val in [('000728','2020-10-22',9.36),('600179','2020-12-07',5.09)]:
   if c==k:ref[days.get_loc(dd)]=val
  assert (ref>0).all(),c
  Q1.append(pp[:,30:91].astype(np.float32));V1.append(vv[:,30:91].astype(np.float64));C1.append(close.astype(np.float32));REF.append(ref.astype(np.float32));actions[c]=act
  hh=hashlib.sha256()
  with p.open('rb') as f0:
   for b in iter(lambda:f0.read(1024*1024),b''):hh.update(b)
  hashes[c]=dict(sha256=hh.hexdigest(),bytes=p.stat().st_size,folder=str(f.relative_to(R)))
  if (ii+1)%50==0:print('minute selected',ii+1,len(N),flush=True)
 np.savez_compressed(cache,codes=np.array(N),prices=np.stack(Q1,axis=1),volumes=np.stack(V1,axis=1),close=np.stack(C1,axis=1),ref=np.stack(REF,axis=1))
 (O/'actions.json').write_text(json.dumps(actions,indent=2));(O/'minute_input_manifest.json').write_text(json.dumps(hashes,indent=2))
 print('minute cache complete',len(N),flush=True)
Z=np.load(cache);assert list(Z['codes'])==list(N);prices=Z['prices'];volumes=Z['volumes'];cl=Z['close'];refs=Z['ref'];CI={c:i for i,c in enumerate(N)};et=CI['510300']
A=json.loads((O/'actions.json').read_text());acts={CI[c]:{int(x['j']):x for x in z} for c,z in A.items()}
F=np.load(O/'day_status.npz');st=np.full((len(days),len(N)),2,np.int8);de=np.zeros_like(st,bool)
for i,c in enumerate(F['codes']):st[:,CI[str(c)]]=F['st'][:,i];de[:,CI[str(c)]]=F['dead'][:,i]
st[:,et]=0
plan={(v.group,v.h,v.clock,int(v.entry)):(v.state,{k:[CI[c] for c in getattr(v,k).split()] for k in ['value','lowvol']}) for v in P.itertuples()}
def fee(x,stock,sell):return max(5.,x*.0003)+(x*.001 if stock and sell else 0.)
def sim(g,h,clock,capital,slip,policy,participation):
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
 for h in [20,40]:
  for clock in [0,h//2]:
   for capital in [100000,500000]:
    for participation in [.01,.005]:
     slip=.002
     for pol in ['value','nonbear_value','lowvol','nonbear_lowvol','etf','nonbear_etf']:
      Q,X=sim(g,h,clock,capital,slip,pol,participation);X.update(group=g,h=h,clock=clock,capital=capital,slip=slip,policy=pol,participation=participation);trades.append(X)
      Q['group']=g;Q['h']=h;Q['clock']=clock;Q['capital']=capital;Q['slip']=slip;Q['policy']=pol;Q['participation']=participation;curves.append(Q)
      rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1
      for per,m in [('early',Q.date<'2024-01-01'),('recent',Q.date>='2024-01-01'),('all',np.ones(len(Q),bool))]:
       rv=rr[m].to_numpy();eq=np.r_[1,np.cumprod(1+rv)];rows.append(dict(group=g,h=h,clock=clock,capital=capital,slip=slip,policy=pol,participation=participation,period=per,days=len(rv),total=eq[-1]-1,annual=eq[-1]**(252/len(rv))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),cash_mean=(Q.cash[m]/Q.nav[m]).mean()))
 print('accounts done',g,flush=True)
S=pd.DataFrame(rows);T=pd.DataFrame(trades).fillna(0);S.to_csv(O/'summary.csv',index=False);T.to_csv(O/'trades_summary.csv',index=False);pd.concat(curves,ignore_index=True).to_csv(O/'curves.csv',index=False)
U=S.groupby(['h','clock','capital','slip','participation','policy','period']).agg(total=('total','mean'),annual=('annual','mean'),dd=('dd','mean'),worst_ann=('annual','min'),cash=('cash_mean','mean')).reset_index();U.to_csv(O/'aggregate.csv',index=False)
print(U.query("slip==0.002")[['h','capital','clock','participation','policy','period','total','annual','dd','worst_ann','cash']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(T.groupby(['h','capital','slip','participation','policy'])[['planned','filled_seats','unfilled_seats','buy_orders','sell_orders','blocked_exit_days','open_end','corp_events','dividend','paid']].sum().to_string())
(O/'result.json').write_text(json.dumps(dict(accounts=len(T),days=int(len(days)-start),minutes_per_window=60,last=str(days[-1].date()),sources=len(N)),indent=2))
