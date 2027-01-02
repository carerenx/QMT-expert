from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path.cwd();O=R/'research/dot_segregated_defensive_reserve_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
protocol=dict(scope='Separate 50,000 total hypothetical capital: original historical 30k pulse account plus 20k reserve never borrowed or moved into pulse; compare original 50k continuous native, and 30k+20k cash control. Native exact 60 episode partition covers all 1353 days, previous uncorrected ledger source (post-tax correction independently documented, not fabricated here); reserve real daily raw bond/gold ETF prices reobtained from same prior public URLs, aggregate cumulative returns/min/max/median amount match former independent source audits exactly; raw response hashes differ, not claimed byte identical. Two predefined asset baskets 511010/518880 & 511260/159934. Static bond/gold/naive half and minimum bond lot preserve, 20-day two-clock dynamic absolute trend and equity risk-off gold; no lever, no reallocating pulse cash. Realistic integer shares, actual disclosed cash distribution and payment, official exact 159934 0.948126035 split ceil on 2025-09-22 market effective, no stamp, minimum5/.03%, normal actual open +5bp cost, pressure daily high buy/low sell +15bp cost proxy (not true minute fills), previous/current 1% daily share volume cap, no same day sale of new lots. Separate funds avoid cash handoff collision. No actual broker/account use.',risk='Combined observed NAV only at 60 actual pulse episode boundaries, not exact daily or intraday portfolio risk. Conservative price envelope from daily high/low of all pre/post reserve inventories. For each pulse episode with start P0, end P1, maximum intraepisode drawdown d<=0, P_t is bounded below P0*(1+d), above P1/(1+d) if episode marks include initial NAV. Combined maxDrawdown upper envelope from prior peak upper and trough lower; endpoint drawdown is lower bound on true maximum, not exact combined risk. Show period shifts and opportunity cost vs all 50k pulse, not user-specific allocation advice.',issuer='https://cdn.efunds.com.cn/owch/data/bulletin/20250922/%E6%98%93%E6%96%B9%E8%BE%BE%E5%9F%BA%E9%87%91%E7%AE%A1%E7%90%86%E6%9C%89%E9%99%90%E5%85%AC%E5%8F%B8%E5%85%B3%E4%BA%8E%E6%98%93%E6%96%B9%E8%BE%BE%E9%BB%84%E9%87%91%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E5%9F%BA%E9%87%91%E4%BB%BD%E9%A2%9D%E5%90%88%E5%B9%B6%E7%BB%93%E6%9E%9C%E7%9A%84%E5%85%AC%E5%91%8A.pdf; 2025 annual report confirms 9 decimal ratio.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
Q=pd.read_csv(O/'defensive_daily.csv',dtype={'code':str});P=D/'dot_cross_asset_20270102';A=pd.read_csv(P/'actions.csv',dtype={'code':str}).drop_duplicates(['code','date']);audit0=pd.read_csv(P/'audit.csv',dtype={'code':str});cal=sorted(Q.date.unique());di={d:j for j,d in enumerate(cal)};codes=['511010','518880','511260','159934'];C={c:i for i,c in enumerate(codes)};baskets=[('A',[0,1]),('B',[2,3])]
def mat(k):return Q.pivot(index='date',columns='code',values=k).reindex(index=cal,columns=codes).to_numpy()
op=mat('open');cl=mat('close');hi=mat('high');lo=mat('low');vol=mat('volume_lot')*100;amt=mat('amount');assert np.isfinite(np.c_[op,cl,hi,lo,vol,amt]).all() and (lo<=op).all() and (op<=hi).all() and (lo<=cl).all() and (cl<=hi).all()
ca=np.zeros_like(cl);sp=np.ones_like(cl);actions={};qa=[]
for z in A.itertuples():
 if z.code in C and z.date in di:
  j=di[z.date];k=C[z.code];ca[j,k]=z.cash;sp[j,k]=z.split;actions[j,k]=(float(z.cash),float(z.split),z.payment)
oldadj=np.cumprod(cl/((np.vstack([cl[0],cl[:-1]])-ca)/sp),axis=0)
for k,c in enumerate(codes):
 z=audit0[audit0.code==c].iloc[0];r=oldadj[-1,k]-1;err=r-z.price_return;assert abs(err)<1e-10 and cl[:,k].min()==z.min_price and cl[:,k].max()==z.max_price and abs(np.median(amt[:,k])-z.liquidity_median)<.01;qa.append(dict(code=c,dates=len(cal),old_return=z.price_return,new_return=r,difference=err,min_price=cl[:,k].min(),max_price=cl[:,k].max(),median_amount=np.median(amt[:,k])))
pd.DataFrame(qa).to_csv(O/'aggregate_source_check.csv',index=False)
j=di['2025-09-22'];k=C['159934'];assert sp[j,k]==.9481;sp[j,k]=.948126035;actions[j,k]=(0.,.948126035,'2025-09-22');ref=(np.vstack([cl[0],cl[:-1]])-ca)/sp;adj=np.cumprod(cl/ref,axis=0)
M=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});em=M[M.code=='510300'].set_index('date').reindex(cal).market_adj.to_numpy();B=pd.read_csv(R/'data/daily_breadth.csv');B=B[B.excluded_group==-1].set_index('date').reindex(cal);start=di['2021-01-06'];end=di['2026-08-06'];cap=20000;arms=['cash','bond','gold','naive_equal','lot_mix','asset_trend','risk_off_gold'];orders=[];daily=[];actlog=[];checks=[];summary=[];combined=[];episodes=[]
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv');E=E[E.policy=='har_residual'];EP={}
for cap0 in [30000,50000]:
 W=E[E.capital==cap0].sort_values('start').copy();assert len(W)==60 and W.days.sum()==end-start+1;W['pulse_end']=cap0*(1+W.base).cumprod();W['pulse_start']=np.r_[cap0,W.pulse_end.to_numpy()[:-1]];EP[cap0]=W
 assert abs(W.pulse_end.iloc[-1]-(82500 if cap0==30000 else 132300))<1000
def fee(g,imp):return max(5.,g*.0003)+g*imp
def weights(arm,j,ix,nav):
 b,g=ix
 one=math.ceil(100*cl[j-1,b]*1.02+fee(100*cl[j-1,b]*1.02,.0015))
 mix=np.array([min(nav,max(.5*nav,one))/nav,max(0.,nav-max(.5*nav,one))/nav]) if nav>=one else np.array([0.,1.])
 if arm=='cash':return np.zeros(2)
 if arm=='bond':return np.array([1.,0.])
 if arm=='gold':return np.array([0.,1.])
 if arm=='naive_equal':return np.ones(2)/2
 if arm=='lot_mix':return mix
 if arm=='asset_trend':
  r=adj[j-1,ix]/adj[j-21,ix]-1;ok=r>0
  return mix if ok.all() else np.eye(2)[int(np.argmax(r))] if ok.any() else np.zeros(2)
 gold=adj[j-1,g]/adj[j-61,g]-1;r20=em[j-1]/em[j-21]-1;risk=float(B.iloc[j-1].b20)<.4 and r20<0
 return np.array([0.,1.]) if risk and gold>0 else np.array([1.,0.])
def sim(basket,ix,arm,clock,sc):
 cash=float(cap);qty=np.zeros(2,np.int64);due={};last=float(cap);out=[];floor_cash=cash;order0=len(orders);err=0.;acts=0;min_lot0=0;imp=.0005 if sc=='normal' else .0015;flow=1. if sc=='normal' else .5;priorw=None
 for j in range(start,end+1):
  date=cal[j];old=qty.copy()
  for l,k in enumerate(ix):
   if qty[l]<=0 or (j,k) not in actions:continue
   gross,split,pay=actions[j,k];n=int(qty[l]);acts+=1
   if gross:due[pay]=due.get(pay,0.)+n*gross
   if split!=1:qty[l]=math.ceil(n*split-1e-10)
   actlog.append(dict(basket=basket,arm=arm,clock=clock,scenario=sc,date=date,code=codes[k],old=n,new=int(qty[l]),cash=n*gross,payment=pay))
  for pay in list(due):
   if pay<=date:cash+=due.pop(pay)
  after_actions=qty.copy();beforecash=cash;tod=[];lowmark=cash+sum(due.values())+float(qty@lo[j,ix]);highmark=cash+sum(due.values())+float(qty@hi[j,ix]);nav0=cash+sum(due.values())+float(qty@ref[j,ix])
  # Static arms trade once. Dynamic only at fixed interval; no additional cash from pulse.
  reb=j==start or arm in ['asset_trend','risk_off_gold'] and (j-start-clock)%20==0
  if reb:
   w=weights(arm,j,ix,nav0);est=op[j,ix];target=np.floor((nav0*w)/(100*est)).astype(int)*100
   # Same chosen target remains; avoid tiny unnecessary odd-lot churn unless fully liquidating.
   for l,k in enumerate(ix):
    if qty[l]<=target[l]:continue
    q=int(qty[l]) if target[l]==0 else int(qty[l]-target[l])//100*100;capq=int(min(vol[j-1,k],vol[j,k])*.01*flow);q=q if q<=capq else capq//100*100
    if q<=0:continue
    px=op[j,k] if sc=='normal' else lo[j,k];f=fee(q*px,imp);assert q<=after_actions[l];qty[l]-=q;cash+=q*px-f;tod.append((l,-1,q,px,f,cash,capq));lowmark=min(lowmark,cash+sum(due.values())+float(qty@lo[j,ix]));highmark=max(highmark,cash+sum(due.values())+float(qty@hi[j,ix]))
   for l,k in enumerate(ix):
    px=op[j,k] if sc=='normal' else hi[j,k];gap=max(0.,nav0*w[l]-qty[l]*est[l]);avail=min(cash,gap);capq=int(min(vol[j-1,k],vol[j,k])*.01*flow);q=min(max(0,int(target[l]-qty[l]))//100*100,int(avail/(100*px))*100,capq//100*100)
    while q>0 and q*px+fee(q*px,imp)>avail+1e-8:q-=100
    if q<=0:continue
    f=fee(q*px,imp);qty[l]+=q;cash-=q*px+f;tod.append((l,1,q,px,f,cash,capq));lowmark=min(lowmark,cash+sum(due.values())+float(qty@lo[j,ix]));highmark=max(highmark,cash+sum(due.values())+float(qty@hi[j,ix]))
   if j==start:min_lot0=int((qty>0).sum())
   priorw=w
  cc=beforecash;pp=after_actions.copy()
  for l,side,q,px,f,correct,capq in tod:
   pp[l]+=side*q;cc-=side*q*px+f;err=max(err,abs(cc-correct));assert q<=capq and pp[l]>=0 and cc>=-1e-6 and lo[j,ix[l]]<=px<=hi[j,ix[l]]
   orders.append(dict(basket=basket,arm=arm,clock=clock,scenario=sc,date=date,code=codes[ix[l]],side=side,qty=q,price=px,fee=f,cash_after=cc,capacity=capq))
  err=max(err,abs(cc-cash),float(np.max(abs(pp-qty))));assert err<1e-6 and cash>=-1e-6 and (qty>=0).all();nav=cash+sum(due.values())+float(qty@cl[j,ix]);assert lowmark<=nav+1e-7 and highmark>=nav-1e-7;floor_cash=min(floor_cash,cash)
  out.append(dict(date=date,basket=basket,arm=arm,clock=clock,scenario=sc,cash=cash,due=sum(due.values()),nav=nav,low_envelope=lowmark,high_envelope=highmark,ret=nav/last-1,shares_bond=int(qty[0]),shares_gold=int(qty[1])));last=nav
 W=pd.DataFrame(out);daily.append(W);checks.append(dict(basket=basket,arm=arm,clock=clock,scenario=sc,orders=len(orders)-order0,actions=acts,min_cash=floor_cash,error=err,first_seats=min_lot0,remaining_shares=int(qty.sum()),due=sum(due.values())))
 p3=EP[30000];p5=EP[50000];before=50000.;cum_peak=50000.;bound_peak=50000.;bound_dd=0.;curve=[50000.];cashcurve=[50000.];basecurve=[50000.];section=[]
 for a,b in zip(p3.itertuples(),p5.itertuples()):
  assert a.start==b.start and a.last==b.last
  T=W[(W.date>=a.start)&(W.date<=a.last)];assert len(T)==a.days
  reserve=float(T.nav.iloc[-1]);nav=a.pulse_end+reserve;cashnav=a.pulse_end+20000.;base=b.pulse_end
  low=a.pulse_start*(1+a.base_minute_dd)+T.low_envelope.min();high=a.pulse_end/(1+a.base_minute_dd)+T.high_envelope.max();low=min(low,before,nav);high=max(high,before,nav);bound_peak=max(bound_peak,high);bound_dd=min(bound_dd,low/bound_peak-1);cum_peak=max(cum_peak,nav);curve.append(nav);cashcurve.append(cashnav);basecurve.append(base)
  section.append(dict(basket=basket,arm=arm,clock=clock,scenario=sc,start=a.start,last=a.last,mode=a.mode,days=a.days,pulse30k=a.pulse_end,reserve=reserve,combined=nav,cash_combined=cashnav,pulse50k=base,low_envelope=low,high_envelope=high,conditional_dd_bound=bound_dd,end_dd=nav/cum_peak-1));before=nav
 E0=pd.DataFrame(section);episodes.append(E0)
 for pe,T in [('all',E0),('early',E0[E0.start<'2024-01-01']),('recent',E0[E0.start>='2024-01-01'])]:
  i0=T.index[0];c0=50000. if i0==0 else E0.combined.iloc[i0-1];b0=50000. if i0==0 else E0.pulse50k.iloc[i0-1];k0=50000. if i0==0 else E0.cash_combined.iloc[i0-1];v=np.r_[c0,T.combined];base=np.r_[b0,T.pulse50k];cashv=np.r_[k0,T.cash_combined];nd=int(T.days.sum());summary.append(dict(basket=basket,arm=arm,clock=clock,scenario=sc,period=pe,days=nd,combined_end=float(v[-1]),pulse50k_end=float(base[-1]),cash_combined_end=float(cashv[-1]),annual=(v[-1]/v[0])**(252/nd)-1,base_annual=(base[-1]/base[0])**(252/nd)-1,cash_annual=(cashv[-1]/cashv[0])**(252/nd)-1,endpoint_dd=(v/np.maximum.accumulate(v)-1).min(),base_endpoint_dd=(base/np.maximum.accumulate(base)-1).min(),cash_endpoint_dd=(cashv/np.maximum.accumulate(cashv)-1).min(),conditional_dd_bound=bound_dd if pe=='all' else np.nan,reserve_end=float(T.reserve.iloc[-1]),allocation_opportunity_cost=float(v[-1]-base[-1])))
for basket,ix in baskets:
 for arm in arms:
  for clock in ([0,10] if arm in ['asset_trend','risk_off_gold'] else [0]):
   for sc in ['normal','pressure']:sim(basket,ix,arm,clock,sc)
Z=pd.concat(daily,ignore_index=True);Z.to_csv(O/'reserve_daily.csv',index=False);pd.concat(episodes,ignore_index=True).to_csv(O/'combined_episode.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False);pd.DataFrame(actlog).to_csv(O/'actions_audit.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False);S=pd.DataFrame(summary);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(daily),daily=len(Z),orders=len(orders),actions=len(actlog),source_pages=12,source_aggregate_exact=4,ledger_max_error=max(x['error'] for x in checks)),indent=2));print(S.query("period=='all' and scenario=='pressure'")[['basket','arm','clock','reserve_end','combined_end','annual','base_annual','endpoint_dd','conditional_dd_bound','allocation_opportunity_cost']].round(4).to_string(index=False),flush=True)

