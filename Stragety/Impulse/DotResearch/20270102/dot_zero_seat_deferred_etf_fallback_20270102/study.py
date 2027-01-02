from pathlib import Path
import sys,json,hashlib,math
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_seat_deferred_etf_fallback_20270102';O.mkdir(exist_ok=True);P=R/'dot_baostock_5m_etf_full_20270102';S=R/'dot_etf_expansion_20270102'
protocol=dict(scope='Executable-in-model ETF counterfactual of frozen native impulse market-state schedule. Three preset fixed ETFs, equal three, state rank (dip highest prior20 realized vol / jump highest older10 momentum), separate dip/jump-only rank, all using original 12/3-day hold and t+3 positive 510300 recovery budget. Do not choose a retrospective winning ETF. Continuous 2021-Aug6 native base and strict clocks, 2/3/5w, actual 5m aggregation of verified 1m source; independent event reset 2020/old/late fixed 61 dates, true5m for late. Compare original corrected continuous native and same event original 5m resets. Historical fixed signal schedule is conditional on native qualification, not fully independent ETF strategy.',execution='integer 100 shares, T+1, full odd-lot liquidation only, actual high buy/low sale with prior bar 1% limit and conservative 9.5% reference guard for all ETFs; 1% preceding and current volume, normal 5bp and min5/.03% commission, joint half capacity plus 15bp total impact and one true5m bar delay. No stamp duty ETF. Continuous exit 10:35..10:55, entry 10:45..11:25 or after 11:05 if sold that day, no same-bar proceeds; reset 10:05..11:25 same other 5m controls. Frozen new episode force turnover even same ETF; no daily rebalance; retry blocked sale, no unplanned entry after a completed first attempt. Dividends actual disclosed payment date, split verified 510500 ceil; NAV includes receivable. Not broker route or actual fill guarantee.',quality='old actual minute aggregation + late genuine 5m, match independent daily close/amount/volume 1%; no fill on irregular data, report quality. Compare annual/drawdown, matched date reset, trim top3 and block bootstrap, not evidence of independent threshold selection.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
codes=['510300','510500','159915'];A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');D=A['dates'].tolist();di={d:j for j,d in enumerate(D)};d=pd.DatetimeIndex(pd.to_datetime(D));grid=np.r_[575:691:5,785:901:5];X=[];C=[];REF=[];Good=[];ADJ=[];qa=[];acts={};AC=ns['AC'];AP=ns['AP']
for k,c in enumerate(codes):
 V=pq.ParquetFile(S/(c+'.parquet')).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();V=V[(V.timestamp>='2020-01-01')&(V.timestamp<'2026-08-07')].copy();V['date']=V.timestamp.dt.strftime('%Y-%m-%d');m=V.timestamp.dt.hour*60+V.timestamp.dt.minute;V['tick']=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5)
 L=V.groupby(['date','tick'],sort=True).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('turnover','sum')).reset_index();sym=('sz.' if c.startswith('15') else 'sh.')+c;T=pd.read_csv(P/(sym+'_local.csv'),dtype={'time':str});T=T[T.date>='2026-08-07'].copy();T['tick']=T.time.str[8:10].astype(int)*60+T.time.str[10:12].astype(int);Q=pd.concat([L,T[L.columns]]).sort_values(['date','tick']);assert Q.date.drop_duplicates().tolist()==D and len(Q)==len(D)*48 and np.array_equal(Q.tick.to_numpy().reshape(-1,48),np.tile(grid,(len(D),1)))
 z=Q[['open','high','low','close','volume','amount']].to_numpy(float).reshape(-1,48,6);daily=ns['F'][c].reindex(d);cl=daily.close.to_numpy();adj=daily.adj.to_numpy();ref=(daily.close/(daily.adj/daily.adj.shift(1))).to_numpy(copy=True);ref[0]=cl[0]
 ce=abs(z[:,-1,3]-cl);ve=abs(z[:,:,4].sum(1)/daily.volume.to_numpy()-1);ae=abs(z[:,:,5].sum(1)/daily.amount.to_numpy()-1);good=(ce<=.0011)&(ve<=.01)&(ae<=.01)
 X.append(z);C.append(cl);REF.append(ref);ADJ.append(adj);Good.append(good)
 for j,dt in enumerate(D):qa.append(dict(code=c,date=dt,regular=bool(good[j]),close_error=ce[j],vol_rel=ve[j],amt_rel=ae[j]))
 for a in AC[AC.code==c].itertuples():
  y=AP[(AP.code==c)&(AP.date==a.reported)];assert len(y)==1;acts[k,a.effective]=(float(a.cash),float(a.split),str(y.iloc[0].payment))
 for a in AP[(AP.code==c)&(AP.date>'2026-08-20')&(AP.date<='2026-12-31')].itertuples():assert a.split==1;acts[k,a.date]=(float(a.cash),1.,a.payment)
X=np.stack(X,axis=2);C=np.array(C).T;REF=np.array(REF).T;ADJ=np.array(ADJ).T;GOOD=np.array(Good).T;vv=X[:,:,:,4];vwap=np.divide(X[:,:,:,5],vv,out=np.full_like(vv,np.nan),where=vv>0);BAR=GOOD[:,None,:]&(vv>0)&np.isfinite(X).all(3)&(vwap>=X[:,:,:,2]-.002)&(vwap<=X[:,:,:,1]+.002)&(X[:,:,:,1]>=X[:,:,:,2])
pd.DataFrame(qa).to_csv(O/'quality.csv',index=False)
r=np.diff(np.log(ADJ),axis=0,prepend=np.full((1,3),np.nan));arms=['300','500','growth','equal','state_rank','dip_only','jump_only'];orders=[];daily=[];actions=[];checks=[];results=[];chosen=[];summary=[];reset_rows=[];rank_missing=[]
def pick(mode,j,arm):
 if mode=='cash' or arm=='dip_only' and mode!='dip' or arm=='jump_only' and mode!='jump':return np.zeros(3)
 if arm in ['300','500','growth']:return np.eye(3)[['300','500','growth'].index(arm)]
 if arm=='equal':return np.ones(3)/3.
 score=np.std(r[j-20:j],axis=0,ddof=1) if mode=='dip' else r[j-20:j-10].sum(0)
 if not np.isfinite(score).all():rank_missing.append(dict(date=D[j],mode=mode,arm=arm,reason='prior20_incomplete'));return np.zeros(3)
 return np.eye(3)[np.argmax(score)]
def fee(g,impact):return max(5.,g*.0003)+g*impact
def sim(schedule,cap,arm,sc,kind,case,name,save_daily=False):
 cash=float(cap);qty=np.zeros(3,np.int64);due={};weights=np.zeros(3);pending=False;prev_e=-999;last=float(cap);curve=[last];nfill=0;no_buy=0;ledger_err=0.;mincash=cash;od0=len(orders);old_exit=False;d0=[];delayed=0;first=0;prev_exp=0.;nacts=0
 flow=1 if sc=='normal' else .5;impact=.0005 if sc=='normal' else .0015;delay=0 if sc=='normal' else 1
 for z in schedule:
  j,mode,ep,expo=z;dt=D[j];before=qty.copy()
  for k,c in enumerate(codes):
   if qty[k]<=0 or (k,dt) not in acts:continue
   gross,sp,pay=acts[k,dt];old=int(qty[k]);nacts+=1
   if gross:due[pay]=due.get(pay,0.)+old*gross
   if sp!=1:
    assert c=='510500' and dt=='2022-08-29' and abs(sp-1.14539)<1e-10;qty[k]=math.ceil(old*sp-1e-8)
   actions.append(dict(kind=kind,case=case,name=name,capital=cap,arm=arm,scenario=sc,date=dt,code=c,old=old,new=int(qty[k]),cash_div=old*gross,payment=pay))
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  opening=qty.copy();after_action=qty.copy();beforecash=cash;tod=[];fresh=ep!=prev_e;refill=(not fresh and mode=='dip' and prev_exp==.5 and expo==1. and weights.any());soldtoday=False
  if fresh:
   weights=pick(mode,j,arm);pending=bool(weights.any());old_exit=bool(qty.any());prev_e=ep;chosen.append(dict(kind=kind,case=case,name=name,capital=cap,scenario=sc,arm=arm,date=dt,mode=mode,weights=' '.join(str(round(x,6)) for x in weights)))
  if old_exit:
   for m in range((6 if kind=='reset' else 12)+delay,23 if kind=='reset' else 17): # 10:05 or 10:35; no sale same day as purchase, opening quantity only
    for k,c in enumerate(codes):
     if qty[k]<=0:continue
     if not BAR[j,m-1,k] or not BAR[j,m,k]:continue
     prev=X[j,m-1,k];bar=X[j,m,k];px=round(float(bar[2]),3);lim=math.ceil(max(prev[3]*.99,REF[j,k]*.905)*1000-1e-8)/1000
     if px<lim-1e-9:continue
     maxq=int(min(prev[4],bar[4])*.01*flow);q=int(qty[k]) if qty[k]<=maxq else min(int(qty[k])//100*100,maxq//100*100)
     if q<=0:continue
     assert q<=opening[k] and bar[2]-.00051<=px<=bar[1]+.00051;opening[k]-=q;qty[k]-=q;g=q*px;f=fee(g,impact);cash+=g-f;soldtoday=True;tod.append((m,k,-1,q,px,f,cash,maxq,lim));nfill+=1
    if not qty.any():old_exit=False;break
  if not old_exit and (pending or refill) and weights.any():
   # Initial budget only cash; later refill allocated toward target weights on known completed 10am marks.
   if pending:bud=cash*expo*weights
   else:
    mark=X[j,5,:,3];assert np.isfinite(mark).all();nav0=cash+float(qty@mark);gap=np.maximum(0.,nav0*weights-qty*mark);bud=gap*min(1.,cash/gap.sum()) if gap.sum()>0 else gap
   buyfirst=6 if kind=='reset' else (18 if soldtoday else 14)
   if soldtoday:buyfirst=max(buyfirst,max(x[0] for x in tod)+1)
   n0=nfill
   for m in range(buyfirst+delay,23):
    for k,c in enumerate(codes):
     if bud[k]<=0 or not BAR[j,m-1,k] or not BAR[j,m,k]:continue
     prev=X[j,m-1,k];bar=X[j,m,k];px=round(float(bar[1]),3);lim=math.floor(min(prev[3]*1.01,REF[j,k]*1.095)*1000+1e-8)/1000
     if px>lim+1e-9:continue
     maxq=int(min(prev[4],bar[4])*.01*flow);avail=min(cash,bud[k]);q=min(int(avail/(100*px))*100,maxq//100*100)
     while q>0 and q*px+fee(q*px,impact)>avail+1e-8:q-=100
     if q<=0:continue
     assert q%100==0 and bar[2]-.00051<=px<=bar[1]+.00051;g=q*px;f=fee(g,impact);cash-=g+f;bud[k]-=g+f;qty[k]+=q;tod.append((m,k,1,q,px,f,cash,maxq,lim));nfill+=1
   if pending and nfill==n0:no_buy+=1
   pending=False
  elif old_exit and pending:delayed+=1
  # Independent order reconstruction of intraday inventory and cash; mark actual 5m path at each bar.
  pp=np.array(before); # actions were applied in opening position, reconstruct initial actual post-action from endpoint
  pp=qty.copy()
  for m,k,side,q,px,f,cash0,cap0,lim in reversed(tod):pp[k]-=side*q
  assert np.array_equal(pp,after_action);initial_after_actions=pp.copy();cc=beforecash;by=defaultdict(list)
  for a in tod:by[a[0]].append(a)
  for m in range(48):
   for _,k,side,q,px,f,cash0,cap0,lim in by.get(m,[]):
    pp[k]+=side*q;cc-=side*q*px+f;ledger_err=max(ledger_err,abs(cc-cash0));assert pp[k]>=0 and cc>=-1e-6 and q<=cap0;orders.append(dict(kind=kind,case=case,name=name,capital=cap,arm=arm,scenario=sc,date=dt,mode=mode,minute=int(grid[m]),code=codes[k],side=side,qty=q,price=px,fee=f,limit=lim,capacity=cap0,cash_after=cc))
   if kind=='reset' or tod:
    curve.append(cc+sum(due.values())+float(pp@X[j,m,:,3]))
  ledger_err=max(ledger_err,abs(cash-cc),float(np.max(abs(qty-pp))));assert ledger_err<1e-6 and cash>=-1e-6 and (qty>=0).all()
  nav=cash+sum(due.values())+float(qty@C[j]);assert nav>0;curve.append(nav);mincash=min(mincash,cash);d0.append(dict(date=dt,mode=mode,episode=ep,cash=cash,due=sum(due.values()),nav=nav,ret=nav/last-1,shares=' '.join(str(x) for x in qty),open_pending=bool(old_exit or pending)));last=nav;prev_exp=expo
  if len(d0)==1:first=int((qty>0).sum())
  if kind=='reset' and mode=='cash' and not qty.any() and not due:break
 Q=pd.DataFrame(d0);V=np.array(curve);assert len(orders)-od0==nfill;checks.append(dict(kind=kind,case=case,name=name,capital=cap,arm=arm,scenario=sc,days=len(Q),fills=nfill,ledger_error=ledger_err,min_cash=mincash,remaining_shares=int(qty.sum()),due=sum(due.values()),delayed=delayed,no_buy=no_buy,actions=nacts))
 if kind=='reset':
  settled=not qty.any() and not due;return dict(date=name,mode=schedule[0][1],capital=cap,arm=arm,scenario=sc,settled=settled,ret=last/cap-1 if settled else np.nan,marked_dd=float((V/np.maximum.accumulate(V)-1).min()),firstseats=first,fills=nfill)
 Q['capital']=cap;Q['arm']=arm;Q['scenario']=sc;Q['case']=case;daily.append(Q)
 for per,T in [('all',Q),('early',Q[Q.date<'2024-01-01']),('recent',Q[Q.date>='2024-01-01'])]:
  w=np.r_[1.,np.cumprod(1+T.ret)];summary.append(dict(case=case,capital=cap,arm=arm,scenario=sc,period=per,days=len(T),annual=w[-1]**(252/len(T))-1,dd=float((w/np.maximum.accumulate(w)-1).min()),mean_cash=(T.cash/T.nav).mean(),end_nav=float(T.nav.iloc[-1]),orders=nfill,marked_dd=float((V/np.maximum.accumulate(V)-1).min()) if per=='all' else np.nan))
from collections import defaultdict

Z=R/'dot_zero_seat_quote_robustness_20270102';Q0=pd.read_csv(Z/'actual_seat_comparison.csv').query('zero_forecast')
F=R/'dot_zero_seat_etf_all_events_20270102';M=R/'dot_dynamic_constituent_2w_affordability_fallback_20270102'
original_orders=pd.concat([pd.read_csv(p) for p in M.glob('original*_orders_local.csv')]+[pd.read_csv(F/'nov19_orders_local.csv')],ignore_index=True)
D0=pd.read_csv(F/'all_triggered_pairs.csv');D0=D0[['date','capital','scenario','state_arm','original_ret','original_dd','signal_etf_ret','signal_etf_dd','state_etf_ret','state_etf_dd']]
Q0=Q0.merge(D0,on=['date','capital','scenario'],validate='one_to_one');assert len(Q0)==16
decisions=[];out=[]
for z in Q0.itertuples():
 j=di[z.date];confirm=ADJ[j+2,0]/(ADJ[j,0]*X[j,5,0,3]/C[j,0])>1+1e-12;assert confirm==z.confirmed
 q=original_orders[(original_orders.date==z.date)&(original_orders.capital==z.capital)&(original_orders.scenario==z.scenario)&(original_orders.day<=D[j+2])]
 defer=not confirm and len(q)==0
 decisions.append(dict(date=z.date,capital=z.capital,scenario=z.scenario,confirmed=confirm,orders_before_day3=len(q),defer=defer,original_ret=z.original_ret,original_dd=z.original_dd))
 if defer:
  h=12;sched=[(j+t,'dip' if t<h else 'cash',1 if t<h else -1,.5 if t<h else 0.) for t in range(3,h+6)]
  for a in ['300',str(int(z.state_arm))]:
   v=sim(sched,z.capital,a,z.scenario,'reset','deferred',z.date);out.append(dict(**v,original_ret=z.original_ret,original_dd=z.original_dd,immediate_ret=z.signal_etf_ret if a=='300' else z.state_etf_ret))
V=pd.DataFrame(out);V.to_csv(O/'deferred_rounds.csv',index=False);pd.DataFrame(decisions).to_csv(O/'decisions.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders_local.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False);pd.DataFrame(chosen).to_csv(O/'frozen_choice.csv',index=False)
V['delta_original']=V.ret-V.original_ret;V['delta_immediate']=V.ret-V.immediate_ret;V['risk_delta_original']=V.marked_dd-V.original_dd;V.to_csv(O/'paired.csv',index=False)
print(pd.DataFrame(decisions).to_string(index=False));print(V.round(6).to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(eligibility_paths=len(Q0),deferred_decisions=sum(x['defer'] for x in decisions),executed_paths=len(V),settled=int(V.settled.sum()),orders=len(orders),ledger_error=max([x['ledger_error'] for x in checks],default=0)),indent=2))
