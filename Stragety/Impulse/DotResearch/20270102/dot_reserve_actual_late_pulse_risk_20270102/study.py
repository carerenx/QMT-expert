from pathlib import Path
import json,hashlib,math
import numpy as np,pandas as pd
R=Path.cwd();O=R/'research/dot_reserve_actual_late_pulse_risk_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_reserve_etf_late_intraday_source_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102';Q=R/'research/dot_defensive_reserve_true_5m_event_transfer_20270102';E=R/'research/dot_segregated_defensive_reserve_20270102'
protocol=dict(scope='Same static separate 30k original pulse +20k cash/bond/gold/equal, two fixed reserve baskets, actual late5m/15m gold/bond source312, original 4 real native five-minute reset rounds from234. Actual 5m reserve source only11/19 event, 15m all four, scales distinct. Same-date reset reserve is hypothetical illustration only (native future trigger unknown before), and independently static actual reserve held from source start, proportional 20k window return (not fresh integer). 10:00/10:30 completed observed bar, next actual bar normal, extra bar delay joint, up to4 bars, price limits previous close±1%, actual bar high buy/low sell, 1%/.5% volume, 100 shares min5/.03% fees and5/15bp impact, no stamp. Cash securities separately, actual dividend due dates, no new shared funding. Sell scheduled native final day same clock then up to3 sessions, no invented sales or holding marks. For exact daily combined mark use 234 actual stock daily marks plus actual reserve closing marks. Native intraepisode actual 5m DD and daily closing sequence provide L/U constraints; reserve actual bar envelopes before/after fills give conditional combined 5-minute mark peak/trough upper drawdown bound by ordered pair minimization, not exact synchronized native minute values or full 1m risk. Mark risk only when target data quality passed. Compare prior daily proxy 297, actual 5m native base; no new candidate promotion.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
raw=pd.read_csv(P/'intraday.csv',dtype={'code':str});qa=pd.read_csv(P/'daily_audit.csv',dtype={'code':str});A=pd.read_csv(E/'defensive_daily.csv',dtype={'code':str});codes=['511010','518880','511260','159934'];ci={c:i for i,c in enumerate(codes)};cal=sorted(A.date.unique());di={d:i for i,d in enumerate(cal)};sets={'A':np.array([0,1]),'B':np.array([2,3])}
def mat(k):return A.pivot(index='date',columns='code',values=k).reindex(index=cal,columns=codes).to_numpy()
op=mat('open');cl=mat('close');actions={}
for z in pd.read_csv(D/'dot_cross_asset_20270102/actions.csv',dtype={'code':str}).drop_duplicates(['code','date']).itertuples():
 if z.code in ci and z.date in di:actions[di[z.date],ci[z.code]]=(z.cash,z.split,z.payment)
ref=np.vstack([cl[0],cl[:-1]]).copy()
for (j,k),(ca,sp,pay) in actions.items():ref[j,k]=(ref[j,k]-ca)/sp
M={};G={};TIM={}
for scale,T in raw.groupby('scale'):
 t=sorted(T.time.unique());TIM[scale]=t
 for date,W in T.groupby('date'):
  a=np.full((len(t),4,5),np.nan);g=np.zeros(4,bool)
  for c,V in W.groupby('code'):
   a[:,ci[c],:]=V.set_index('time').reindex(t)[['open','high','low','close','volume']].to_numpy();g[ci[c]]=bool(V.quality.all() and len(V)==len(t))
  M[scale,date]=a;G[scale,date]=g
def fee(x,im):return max(5,x*.0003)+x*im
orders=[];acts=[];allpaths=[];checks=[]
def sim(scale,basket,arm,time0,cost,entry,exit,liquidate,event):
 ix=sets[basket];w=np.zeros(4);w[ix]=np.array([1.,0.]) if arm=='bond' else np.array([0.,1.]) if arm=='gold' else np.array([.5,.5]) if arm=='equal' else np.zeros(2)
 q0=TIM[scale].index(time0);nb=len(TIM[scale]);im=.0005 if cost=='normal' else .0015;lag=0 if cost=='normal' else 1;part=.01 if cost=='normal' else .005;end=max(d for s,d in M if s==scale);e=di[entry];t=di[exit];last=min(di[end],t+3 if liquidate else t);key=dict(scale=scale,basket=basket,arm=arm,time=time0,scenario=cost,event=event,entry=entry,scheduled_exit=exit)
 cash=20000.;qty=np.zeros(4,np.int64);costk=np.zeros(4);due={};lastmarks=cl[e-1].copy();full_quality=True;out=[];days=[];od0=len(orders);ad0=len(acts);error=0.;nblocked=0;actual_exit=exit
 for j in range(e,last+1):
  date=cal[j];T=M.get((scale,date));g=G.get((scale,date),np.zeros(4,bool))
  for k in np.flatnonzero(qty):
   if (j,k) in actions:
    ca,sp,payday=actions[j,k];old=int(qty[k]);qty[k]=int(round(old*sp));div=old*ca
    if div:due[payday]=due.get(payday,0.)+div
    acts.append(dict(**key,date=date,code=codes[k],old=old,new=int(qty[k]),cash_div=div,payment=payday))
  for d in list(due):
   if d<=date:cash+=due.pop(d)
  if T is None:
   if qty.any():full_quality=False
   continue
  if (qty.astype(bool)&~g).any():full_quality=False
  for b in range(nb):
   mark=T[b,:,3];low=np.where(np.isfinite(T[b,:,2]),T[b,:,2],lastmarks);high=np.where(np.isfinite(T[b,:,1]),T[b,:,1],lastmarks);l=cash+sum(due.values())+qty@low;h=cash+sum(due.values())+qty@high
   if j==e and q0+1+lag<=b<=min(nb-1,q0+4+lag):
    for k in np.flatnonzero(w):
     if not g[k]:nblocked+=1;continue
     p=T[b,k,1];prev=T[b-1,k,3];v=T[b,k,4];v0=T[b-1,k,4];r=ref[j,k]
     if not np.isfinite([p,prev,v,v0,r]).all() or p>prev*1.01+1e-8 or p/r>=1.095:nblocked+=1;continue
     avail=min(cash,20000*w[k]-costk[k]);lim=int(min(v,v0)*part)//100*100;q=min(int(avail/(100*p))*100,lim)
     while q>0 and q*p+fee(q*p,im)>avail+1e-8:q-=100
     if q<=0:continue
     f=fee(q*p,im);cash-=q*p+f;qty[k]+=q;costk[k]+=q*p+f;orders.append(dict(**key,date=date,bar=TIM[scale][b],code=codes[k],side=1,qty=q,price=p,fee=f,cash_after=cash,capacity=lim))
     l=min(l,cash+sum(due.values())+qty@low);h=max(h,cash+sum(due.values())+qty@high)
   if liquidate and j>=t and q0+1+lag<=b<=min(nb-1,q0+4+lag):
    for k in np.flatnonzero(qty):
     if not g[k]:nblocked+=1;continue
     p=T[b,k,2];prev=T[b-1,k,3];v=T[b,k,4];v0=T[b-1,k,4];r=ref[j,k]
     if not np.isfinite([p,prev,v,v0,r]).all() or p<prev*.99-1e-8 or p/r<=.905:nblocked+=1;continue
     lim=int(min(v,v0)*part)//100*100;q=min(int(qty[k]),lim)
     if q<=0:continue
     f=fee(q*p,im);cash+=q*p-f;qty[k]-=q;orders.append(dict(**key,date=date,bar=TIM[scale][b],code=codes[k],side=-1,qty=q,price=p,fee=f,cash_after=cash,capacity=lim))
     l=min(l,cash+sum(due.values())+qty@low);h=max(h,cash+sum(due.values())+qty@high)
   lastmarks=np.where(np.isfinite(mark),mark,lastmarks);nav=cash+sum(due.values())+qty@lastmarks
   assert cash>=-1e-6 and l<=nav+1e-6 and h>=nav-1e-6
   out.append(dict(date=date,time=TIM[scale][b],nav=nav,low=l,high=h))
  days.append(dict(date=date,nav=nav,cash=cash,due=sum(due.values()),qty=' '.join(map(str,qty)),quality=full_quality))
  if liquidate and j>=t and not qty.any():actual_exit=date;break
 # Independent chronological ledger from explicit action/order journal and pay dates, all assets integer.
 cc=20000.;pp=np.zeros(4,np.int64);dd={};OF=pd.DataFrame(orders[od0:]);AF=pd.DataFrame(acts[ad0:])
 for d in [x['date'] for x in days]:
  if not AF.empty:
   for a in AF[AF.date==d].itertuples():
    k=ci[a.code];assert pp[k]==a.old;pp[k]=a.new
    if a.cash_div:dd[a.payment]=dd.get(a.payment,0.)+a.cash_div
  for x in list(dd):
   if x<=d:cc+=dd.pop(x)
  if not OF.empty:
   for a in OF[OF.date==d].itertuples():
    k=ci[a.code];pp[k]+=a.side*a.qty;cc-=a.side*a.qty*a.price+a.fee;assert pp[k]>=0 and a.qty<=a.capacity and cc>=-1e-6;error=max(error,abs(cc-a.cash_after))
 error=max(error,abs(cc-cash),float(np.max(abs(pp-qty))),abs(sum(dd.values())-sum(due.values())));assert error<1e-7
 W=pd.DataFrame(out);Z=pd.DataFrame(days);checks.append(dict(**key,full_quality=full_quality,settled=not qty.any(),cash=cash,due=sum(due.values()),remaining=int(qty.sum()),error=error,orders=len(orders)-od0,blocked=nblocked));return W,Z,full_quality,not qty.any(),actual_exit
# Independent preexisting reserve positions from first complete source day until last; no event timing.
static={}
for scale in (5,15):
 av=sorted(d for s,d in M if s==scale)
 for basket in sets:
  for arm in ('cash','bond','gold','equal'):
   for sc in ('normal','joint'):
    W,Z,g,settled,x=sim(scale,basket,arm,'10:00:00',sc,av[0],av[-1],False,'static');static[scale,basket,arm,sc]=Z.set_index('date');Z['scale']=scale;Z['basket']=basket;Z['arm']=arm;Z['scenario']=sc;Z['event']='static';allpaths.append(Z)
L=pd.read_csv(R/'repo/Stragety/Impulse/DotResearch/20270102/dot_native_late_true_5m_rounds_20270102/daily_local.csv');T0=pd.read_csv(R/'repo/Stragety/Impulse/DotResearch/20270102/dot_native_late_true_5m_rounds_20270102/summary.csv');old=pd.read_csv(Q/'paired_events.csv');out=[]
for date,T in L.groupby('date'):
 for scale in (5,15):
  avail=sorted(d for s,d in M if s==scale)
  if date<avail[0]:continue
  for sc in ('normal','joint'):
   t3=T[(T.capital==30000)&(T.scenario==sc)].set_index('day').sort_index();t5=T[(T.capital==50000)&(T.scenario==sc)].set_index('day').sort_index();assert list(t3.index)==list(t5.index)
   last=t3.index[-1];a=T0[(T0.date==date)&(T0.capital==30000)&(T0.scenario==sc)].iloc[0];b=T0[(T0.date==date)&(T0.capital==50000)&(T0.scenario==sc)].iloc[0];dc=1+a.marked_dd
   for basket in sets:
    for arm in ('cash','bond','gold','equal'):
     for time0 in ('10:00:00','10:30:00'):
      W,Z,quality,settled,ex=sim(scale,basket,arm,time0,sc,date,last,True,date);assert not W.empty
      n3=t3.nav.reindex(Z.date).ffill().fillna(30000).to_numpy();n5=t5.nav.reindex(Z.date).ffill().fillna(50000).to_numpy();assert abs(n3[-1]-t3.nav.iloc[-1])<1e-5
      # Native 5m interval bounds constrained by actual closing marks, and terminal settled cash.
      low=np.maximum.accumulate(np.r_[30000,n3[:-1]])*dc;high=np.minimum.accumulate(n3[::-1])[::-1]/dc
      after=Z.date>last;low[after]=n3[after];high[after]=n3[after];assert (low<=n3+1e-6).all() and (high>=n3-1e-6).all()
      Lmap=dict(zip(Z.date,low));Umap=dict(zip(Z.date,high));nl=np.r_[30000,W.date.map(Lmap)];nu=np.r_[30000,W.date.map(Umap)];rl=np.r_[20000,W.low];ru=np.r_[20000,W.high];i,j=np.triu_indices(len(nl));xx=np.stack([nl[i],nu[i],np.clip(nl[j]/dc,nl[i],nu[i])]);yy=np.maximum(nl[j],dc*xx);bound=float(((yy+rl[j])/(xx+ru[i])).min()-1)
      v=np.r_[50000,n3+Z.nav.to_numpy()];dd=(v/np.maximum.accumulate(v)-1).min();assert bound<=dd+1e-8
      prior=cal[di[date]-1];stat=static[scale,basket,arm,sc];statret=np.nan if prior not in stat.index else stat.loc[last].nav/stat.loc[prior].nav-1
      o=old[(old.date==date)&(old.basket==basket)&(old.scenario==sc)&(old.arm==('naive_equal' if arm=='equal' else arm))]
      assert len(o)==1;out.append(dict(scale=scale,date=date,scenario=sc,basket=basket,arm=arm,time=time0,settled=settled,quality=quality,actual_exit=ex,base=a.ret*.6 if False else b.ret,base5m_dd=b.marked_dd,primary_ret=a.ret,combined=v[-1]/50000-1,daily_dd=dd,conditional_5m_bound=bound,reserve_return=W.nav.iloc[-1]/20000-1,prior_daily_proxy=o.iloc[0].liquidated,continuous_reserve_proxy=(t3.nav.iloc[-1]+20000*(1+statret))/50000-1))
      Z=Z.copy();Z['scale']=scale;Z['basket']=basket;Z['arm']=arm;Z['scenario']=sc;Z['event']=date;Z['time']=time0;Z['native3']=n3;Z['native5']=n5;Z['combined']=v[1:];allpaths.append(Z)
J=pd.DataFrame(out);J.to_csv(O/'paired_rounds.csv',index=False);pd.concat(allpaths,ignore_index=True).to_csv(O/'daily_paths.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False);pd.DataFrame(acts).to_csv(O/'actions.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(J),settled=int(J.settled.sum()),clean=int((J.settled&J.quality).sum()),dates=J.groupby('scale').date.nunique().to_dict(),orders=len(orders),max_ledger=max(x['error'] for x in checks)),indent=2));print((O/'result.json').read_text());print(J.query("basket=='A' and arm=='gold' and time=='10:00:00' and scenario=='joint'")[['scale','date','base','combined','prior_daily_proxy','continuous_reserve_proxy','daily_dd','conditional_5m_bound','base5m_dd']].round(5).to_string(index=False),flush=True)

