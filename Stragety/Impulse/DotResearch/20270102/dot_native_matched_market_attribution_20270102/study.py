from pathlib import Path
from collections import defaultdict,deque
import sys,hashlib,json
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_native_matched_market_attribution_20270102';O.mkdir(exist_ok=True)
B=R/'dot_native_jump_threshold_actual_reference_tax_20270102';S=R/'dot_etf_expansion_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
protocol=dict(scope='Offline attribution of six corrected native accounts, 2/3/5w base and strict 2.6. Every actual simulated stock fill FIFO uses same-dollar market ETF shadow at identical observed 1m clock, 510300/510500/159915. Fractional shares and corporate-action total-return index are diagnostic, not executable alternative. Separate stock fees, stock cash dividends, original selection/market contribution. Last open lot marked actual close; no future liquidation claimed. No production changes.',clock='native minute integer 0=09:30, 120=11:30, 121=13:01, 240=15:00; compare close-to-close and conservative ETF buy high/sell low range. Same stock commission and net ETF 20bp diagnostic separately.',statistics='episode aggregation, whole-period and time split, remove best 3 episodes based separately on residual; conditional timing placebo via same year common date shifts, truncated at complete data, no claim of independent statistical significance.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str});acts={(x.code,x.date):x for x in A.itertuples()}
cal=pd.read_csv(R/'v64/data/calendar.csv').date.tolist();ix={d:k for k,d in enumerate(cal)};nt=len(cal);times=np.r_[570:691,781:901]
codes=['510300','510500','159915'];EA=pd.read_csv(S/'actions_effective.csv',dtype={'code':str});M={};audit=[]
for c in codes:
 p=S/(c+'.parquet');T=pq.ParquetFile(p).read(columns=['timestamp','high','low','close']).to_pandas();T['date']=T.timestamp.dt.strftime('%Y-%m-%d');T=T[T.date.isin(cal)].copy();assert T.date.drop_duplicates().tolist()==cal
 actual=T.timestamp.dt.hour*60+T.timestamp.dt.minute
 assert np.array_equal(actual.to_numpy(),np.tile(times,nt)),c
 X=T[['high','low','close']].to_numpy().reshape(nt,241,3);close=X[:,-1,2];cash=np.zeros(nt);split=np.ones(nt)
 for a in EA[EA.code==c].itertuples():
  if a.effective in ix:cash[ix[a.effective]]=a.cash;split[ix[a.effective]]=a.split
 ref=(np.r_[close[0],close[:-1]]-cash)/split;adj=np.cumprod(close/ref);fac=np.r_[adj[0],adj[:-1]]/ref;M[c]=X*fac[:,None,None]
 audit.append(dict(code=c,days=nt,rows=len(T),actions=int(np.count_nonzero((cash!=0)|(split!=1))),sha=hashlib.sha256(p.read_bytes()).hexdigest()))
Z=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');dix={d:k for k,d in enumerate(Z['dates'].tolist())};ci={c:k for k,c in enumerate(Z['codes'].tolist())};rows=[];ledger=[]
for cap in [20000,30000,50000]:
 for case in ['base','strict']:
  P=B/f'{cap}_{case}';Q=pd.read_csv(P/'daily.csv');N=pd.read_csv(P/'minutes.csv');F=pd.read_csv(P/'fills.csv',dtype={'code':str});assert Q.day.tolist()==N.day.tolist();tape={d:x for d,x in F.groupby('date',sort=False)};lots=defaultdict(deque);episode=0;current=None;grossbuy=0;grosssell=0;fees=0;divtotal=0;posval=0
  def record(l,qty,day,t,price,fee,closed):
   global rows
   frac=qty/l['qty'];principal=l['gross']*frac;bf=l['fee']*frac;div=l['div']*frac;sf=fee;actual=qty*price-principal-bf-sf+div
   z=dict(capital=cap,case=case,episode=l['episode'],mode=l['mode'],entry_date=l['entry'],buy_date=l['day'],buy_minute=l['minute'],exit_date=day,exit_minute=t,stock=l['code'],qty=qty,principal=principal,buy_fee=bf,sell_fee=sf,dividend=div,actual_pnl=actual,closed=closed)
   j=ix[l['day']];k=ix[day];a=l['minute']
   for c in codes:
    x=M[c];growth=x[k,t,2]/x[j,a,2];g_low=x[k,t,1]/x[j,a,0]
    z[c+'_market_gross']=principal*(growth-1);z[c+'_market_same_fee']=principal*(growth-1)-bf-sf;z[c+'_market_range_same_fee']=principal*(g_low-1)-bf-sf;z[c+'_market_20bp']=principal*(growth-1)-.001*principal*(1+growth);z[c+'_residual']=actual-z[c+'_market_same_fee']
   rows.append(z);l['gross']-=principal;l['fee']-=bf;l['div']-=div;l['qty']-=qty
  for a in N.itertuples():
   day=a.day;mode=a.mode
   if (mode=='dip' and a.left==11) or (mode=='jump' and a.left==2):episode+=1;current=(episode,mode,day)
   for c,queue in list(lots.items()):
    z=acts.get((c,day))
    if z is None or not queue:continue
    for l in queue:
     qty=l['qty'];v=float(z.cash)*.8
     if (c,day)==('600570','2022-08-18'):v-=.06
     if (c,day)==('601601','2021-06-30'):v+=.08
     l['div']+=qty*v;divtotal+=qty*v;new=qty*float(z.split);assert abs(new-round(new))<1e-7;l['qty']=int(round(new))
   W=tape.get(day)
   if W is None:continue
   for x in W.itertuples():
    c=x.code;qty=int(x.qty);p=float(x.price);fee=float(x.fee);t=int(x.minute);assert 0<=t<=240;fees+=fee
    if qty>0:
     assert current and mode==current[1];lots[c].append(dict(code=c,qty=qty,gross=qty*p,fee=fee,div=0.,day=day,minute=t,episode=current[0],mode=mode,entry=current[2]));grossbuy+=qty*p
    else:
     left=-qty;grosssell+=left*p
     while left:
      assert lots[c];l=lots[c][0];n=min(left,l['qty']);record(l,n,day,t,p,fee*n/(-qty),True);left-=n
      if l['qty']==0:lots[c].popleft()
  end=Q.day.iloc[-1];j=dix[end]
  for c,queue in lots.items():
   k=ci[('sh.' if c.startswith('6') else 'sz.')+c];p=round(float(Z['close'][j,k]),2)
   for l in queue:
    n=l['qty'];posval+=n*p;record(l,n,end,240,p,0.,False)
  L=pd.DataFrame([x for x in rows if x['capital']==cap and x['case']==case]);actual=float(Q.nav.iloc[-1])-cap;calc=L.actual_pnl.sum();diff=calc-actual;posdiff=posval-(Q.nav.iloc[-1]-Q.cash.iloc[-1]-Q.due.iloc[-1]);ledger.append(dict(capital=cap,case=case,lots=len(L),ep=L.episode.nunique(),actual=actual,computed=calc,difference=diff,posdiff=posdiff,grossbuy=grossbuy,grosssell=grosssell,fees=fees,netdiv=divtotal))
  print('ledger',ledger[-1],flush=True);assert abs(diff)<1e-4 and abs(posdiff)<1e-4,(cap,case,diff,posdiff)
L=pd.DataFrame(rows);L.to_csv(O/'lots_local.csv',index=False);cols=['principal','buy_fee','sell_fee','dividend','actual_pnl']+[c+'_'+k for c in codes for k in ['market_gross','market_same_fee','market_range_same_fee','market_20bp','residual']]
E=L.groupby(['capital','case','mode','episode','entry_date'])[cols].sum().reset_index();E.to_csv(O/'episode.csv',index=False);pd.DataFrame(ledger).to_csv(O/'ledger_audit.csv',index=False);pd.DataFrame(audit).to_csv(O/'source_audit.csv',index=False)
summ=[]
for (cap,case,mode),X in E.groupby(['capital','case','mode']):
 for period,Y in [('all',X),('early',X[X.entry_date<'2024-01-01']),('recent',X[X.entry_date>='2024-01-01'])]:
  if Y.empty:continue
  for c in codes:
   zz=Y[c+'_residual'];summ.append(dict(capital=cap,case=case,mode=mode,period=period,benchmark=c,n=len(Y),principal=Y.principal.sum(),actual_pnl=Y.actual_pnl.sum(),market_same_fee=Y[c+'_market_same_fee'].sum(),market_range_same_fee=Y[c+'_market_range_same_fee'].sum(),market_20bp=Y[c+'_market_20bp'].sum(),residual=zz.sum(),positive_residual=int((zz>0).sum()),residual_drop_best3=zz.sort_values().iloc[:-3].sum() if len(Y)>3 else np.nan,actual_over_principal=Y.actual_pnl.sum()/Y.principal.sum(),residual_over_principal=zz.sum()/Y.principal.sum()))
U=pd.DataFrame(summ);U.to_csv(O/'summary.csv',index=False)
# Fixed global calendar shift of actual lot holding clocks, same duration, same dollars. Every year shift identical within year; use complete lots only (open terminal deliberately excluded).
P=L[L.closed].copy();ng=2000;rng=np.random.default_rng(20270102);out=[]
for (cap,case,mode),X in P.groupby(['capital','case','mode']):
 j=np.array([ix[d] for d in X.buy_date]);k=np.array([ix[d] for d in X.exit_date]);a=X.buy_minute.to_numpy(int);b=X.exit_minute.to_numpy(int);amt=X.principal.to_numpy();years=np.array([int(d[:4]) for d in X.buy_date]);yr=np.unique(years);shift_choices={}
 for y in yr:
  z=years==y; lower=max(-40,-int(j[z].min()));upper=min(40,nt-1-int(k[z].max()));shift_choices[y]=np.array([s for s in range(lower,upper+1) if abs(s)>=5]);assert len(shift_choices[y])>0
 shifts=np.zeros((ng,len(j)),dtype=np.int16)
 for y in yr:shifts[:,years==y]=rng.choice(shift_choices[y],size=ng)[:,None]
 for c in codes:
  Z0=M[c][:,:,2];obs=float((amt*(Z0[k,b]/Z0[j,a]-1)).sum());sim=(amt[None,:]*(Z0[k[None,:]+shifts,b[None,:]]/Z0[j[None,:]+shifts,a[None,:]]-1)).sum(axis=1);out.append(dict(capital=cap,case=case,mode=mode,benchmark=c,lots=len(X),simulations=ng,observed_gross_market=obs,placebo_median=float(np.median(sim)),placebo_q05=float(np.quantile(sim,.05)),placebo_q95=float(np.quantile(sim,.95)),placebo_percentile=float(np.mean(sim<=obs)),note='overlap and optimized historical entry dates; diagnostic only'))
pd.DataFrame(out).to_csv(O/'clock_placebo.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(ledger),lots=len(L),episodes=len(E),max_ledger_error=max(abs(x['difference']) for x in ledger),max_position_error=max(abs(x['posdiff']) for x in ledger),benchmarks=codes,placebo_rows=len(out)),indent=2));print(U[(U.capital==50000)&(U.period=='all')].round(4).to_string(index=False),flush=True);print(pd.DataFrame(out).query("capital==50000").round(3).to_string(index=False),flush=True)

