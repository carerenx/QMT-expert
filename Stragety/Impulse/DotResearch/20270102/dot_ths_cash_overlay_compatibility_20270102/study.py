from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_cash_overlay_compatibility_20270102';O.mkdir(exist_ok=True);B=R/'dot_ths_cross_asset_minute_20270102';N=R/'dot_ths_v312_late_round_20270102'
protocol=dict(scope='actual 2026-11-16 through Dec31 original 50k V312 verified historical account, 2 bond ETFs. Only previous confirmed strategy cash day; safe buffer +/-2% as report27 vs no buffer. Buy from 09:40 next known minute; exit if unsafe at 09:40 or actual native trigger observed 10:00, attempt sale before original 10:11 commitment. Native fixed historical stock orders preserved, collision flagged, no claim reoptimized shared ledger.',execution='100 shares/0.001 tick; public SSE bond ETF intraday round-trip and proceeds usable same day; normal actual close with 5bp conservative slip, pressure actual high/low with 15bp, cap1%/.5% min previous/current real volume, 5/10 minimum fee, exact real amount/volume guard, delayed 3min/first attempt loss in stress. No order connection.',source_rules=['https://etf.sse.com.cn/fund/learning/knowledge/c/5704296.shtml','https://etf.sse.com.cn/fund/quertion/'])
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
Q=pd.read_csv(N/'daily_aggregate.csv',dtype={'day':str});Q=Q[Q.capital==50000].set_index('day');assert Q.index[-1]=='20261207' and Q.position_count.iloc[-1]==0 and Q.due.iloc[-1]==0
clock0=pd.read_csv(R/'dot_ths_minute_probe_20270102/new_etf_trigger_audit.csv');extra=clock0[clock0.date>'2026-12-07'];assert len(extra)==18 and (extra.states_after=='cash:0').all() and (extra.raw=='none').all()
# V312 review ends on settlement. Independently observed post-settlement cash-only clock, no missing market dates or synthetic trading prices.
for ds in extra.date:
 Q.loc[ds.replace('-','')]=Q.loc['20261207'];Q.loc[ds.replace('-',''),'phase']='verified_cash_extension'
dd=pd.DatetimeIndex(pd.to_datetime(Q.index));assert dd[0]==pd.Timestamp('2026-11-16') and dd[-1]==pd.Timestamp('2026-12-31')
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf','exec'),ns);ETF=ns['F']['510300'];D=ETF.adj;safe=((.96*D.shift(10)/D.shift(1)-1)<-.02)&((1.025*D.shift(3)/D.shift(1)-1)>.02)
A=pd.read_csv(R/'dot_ths_minute_probe_20270102/new_etf_trigger_audit.csv').set_index('date');assert A.loc['2026-11-13','states_after']=='cash:0'
tape=json.loads((N/'stress_50000_base_local.json').read_text());required={}
for s in tape:
 vals=[x['qty']*x['limit']+max(5,x['qty']*x['limit']*.0003)+x['qty']*x['limit']*.00152 for x in s['orders'].values() if x['side']==1 and x['start']==41]
 if vals:required[s['day']]=sum(vals)
assert '20261119' in required
acts=pd.read_csv(R/'dot_cross_asset_20270102/actions.csv',dtype={'code':str,'date':str,'payment':str});source=json.loads((B/'source_manifest.json').read_text());man={x['code']:x for x in source};rows=[];daily=[];trades=[];audit=[]
for c in ['511010','511260']:
 p=B/'raw'/(c+'.json');bb=p.read_bytes();assert hashlib.sha256(bb).hexdigest()==man[c]['sha256'];T=pd.DataFrame(json.loads(bb)['data']['quote_data'][0]['value'],columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T['date']=T.time.dt.normalize();T=T[T.date.isin(dd)];assert len(T)==len(dd)*241 and pd.DatetimeIndex(T.time).equals(dd.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(dd)),unit='m'))
 bar=T[['open','high','low','close','volume','amount']].to_numpy().reshape(len(dd),241,6);valid=(bar[:,:,4]>0)&(bar[:,:,5]/np.maximum(bar[:,:,4],1)>=bar[:,:,2]-.011)&(bar[:,:,5]/np.maximum(bar[:,:,4],1)<=bar[:,:,1]+.011)
 D0=pd.read_csv(B/'source_audit.csv',dtype={'code':str});check=D0[(D0.code==c)&D0.date.isin(dd.strftime('%Y-%m-%d'))];assert len(check)==len(dd) and check.grid.all() and (check.ohlc_diff<.00051).all()
 ac=acts[acts.code==c].set_index('date').to_dict('index');raw=json.loads((R/'dot_cross_asset_20270102'/f'{c}_daily.json').read_text());close=pd.Series({pd.Timestamp(a[0]):float(a[2]) for a in raw});ref=close.shift(1)
 for day,a in ac.items():ref.loc[pd.Timestamp(day)]=(ref.loc[pd.Timestamp(day)]-a['cash'])/a['split']
 for frac in [.25,.5,1.]:
  for buffer in [False,True]:
   for pressure in [False,True]:
    cashdelta=0.;hold=0;due={};fees=0.;orders=0;buys=0;sells=0;collision=0;unreleased=0;shortfall=0.;last=0;num_bad=0;run=f'{c}/{frac}/{buffer}/{pressure}';prev_cash=True;peak=50000.;ddelta=0.
    for j,dt in enumerate(dd):
     day=dt.strftime('%Y%m%d');ds=str(dt.date());base_start=50000. if j==0 else float(Q.cash.iloc[j-1]);prev_avail=base_start+cashdelta;native=Q.loc[day];capital=base_start
     if hold and ds in ac:
      a=ac[ds];assert a['split']==1.;due[a['payment']]=due.get(a['payment'],0.)+hold*a['cash']
     for k in list(due):
      if k<=ds:cashdelta+=due.pop(k)
     allow=prev_cash and (not buffer or bool(safe.loc[dt]));win=not prev_cash or not allow
     # Actual historical native 'mode' is observed at 10:00, never used to avoid earlier buy.
     need_priority=native['mode']!='cash';new_trigger=need_priority and prev_cash;before=hold;budget=max(0.,min(frac*capital,base_start+cashdelta));spent=0.;reason='none';blocked=0;lost=False
     def execute(side,m,reason):
      global cashdelta,hold,spent,fees,orders,buys,sells,num_bad,lost
      if pressure and not lost:lost=True;return
      if not (valid[j,m] and valid[j,m-1]):num_bad+=1;return
      b=bar[j,m];p0=bar[j,m-1,3];cap=int(min(b[4],bar[j,m-1,4])*(.005 if pressure else .01)//100)*100
      if cap<100:return
      slip=.0015 if pressure else .0005;base=b[1] if pressure and side>0 else b[2] if pressure else b[3];px=math.ceil(base*(1+slip)*1000-1e-8)/1000 if side>0 else math.floor(base*(1-slip)*1000+1e-8)/1000
      lim=math.floor(min(p0*1.01,ref.loc[dt]*1.10)*1000+1e-8)/1000 if side>0 else math.ceil(max(p0*.99,ref.loc[dt]*.90)*1000-1e-8)/1000
      if side*(px-lim)>1e-9 or px<=0:return
      minimum=10 if pressure else 5
      if side>0:
       avail=min(base_start+cashdelta,budget-spent);qty=min(cap,int(max(0,avail-minimum)/(lim*1.0003)//100)*100)
       if qty<=0:return
      else:qty=min(cap,hold)
      if qty<=0:return
      fee=max(minimum,qty*px*.0003);assert qty%100==0
      if side>0 and qty*px+fee>min(base_start+cashdelta,budget-spent)+1e-6:return
      cashdelta-=side*qty*px+fee;hold+=side*qty;fees+=fee;orders+=1
      if side>0:spent+=qty*px+fee;buys+=1
      else:sells+=1
      assert base_start+cashdelta>=-1e-6 and hold>=0,(run,ds,m,base_start,cashdelta,hold,collision,shortfall)
      trades.append(dict(run=run,date=ds,minute=m,side=side,qty=qty,price=px,fee=fee,cap=cap,limit=lim,reason=reason,hold=hold,cash_delta=cashdelta))
     early0=10+(3 if pressure else 0)
     if j==len(dd)-1:win=True;allow=False # predeclared boundary liquidation
     if hold and win:
      lost=False
      for m in range(early0,21):
       if hold:execute(-1,m,'known_exit')
     elif allow and not hold:
      lost=False
      for m in range(early0,21):execute(1,m,'cash_entry')
     if need_priority:
      lost=False
      for m in range(31+(3 if pressure else 0),40):
       if hold:execute(-1,m,'pulse_priority')
      if hold:unreleased+=1
      if day in required:
       gap=max(0.,required[day]-(base_start+cashdelta));shortfall=max(shortfall,gap);collision+=int(gap>1e-6)
      lost=False
      for m in range(40+(3 if pressure else 0),61):
       if hold:execute(-1,m,'late_release')
     if j==len(dd)-1 and hold:
      lost=False
      for m in range(200,221):
       if hold:execute(-1,m,'boundary_exit')
     inc=cashdelta+hold*bar[j,-1,3]+sum(due.values());nav=float(native.nav)+inc;peak=max(peak,nav);ddelta=min(ddelta,nav/peak-1);daily.append(dict(run=run,date=ds,prior_cash=prev_cash,buffer_safe=bool(safe.loc[dt]),new_trigger=new_trigger,native_mode=native['mode'],hold=hold,cash_delta=cashdelta,due=sum(due.values()),overlay_value=inc,combined_nav=nav));prev_cash=native['mode']=='cash'
     if collision or float(native.cash)+cashdelta< -1e-6:
      if not collision:collision+=1;shortfall=max(shortfall,-float(native.cash)-cashdelta)
      break
    settled=(hold==0 and not due);rows.append(dict(run=run,code=c,fraction=frac,buffer=buffer,pressure=pressure,orders=orders,buys=buys,sells=sells,fees=fees,increment=inc,combined_return=nav/50000-1 if not collision else None,combined_dd=ddelta if not collision else None,unreleased_priority=unreleased,collision=collision,max_shortfall=shortfall,settled=settled,held=hold,due=sum(due.values()),quote_guard_skips=num_bad))
P=pd.DataFrame(rows);P.to_csv(O/'summary.csv',index=False);pd.DataFrame(daily).to_csv(O/'daily_aggregate.csv',index=False);L=pd.DataFrame(trades);L.to_csv(O/'trades_local.csv',index=False)
# Independent transaction/cash arithmetic reconstruction incl dividends.
for r in rows:
 c=r['code'];W=L[L.run==r['run']];a=acts[acts.code==c].set_index('date').to_dict('index');h=0;cc=0.;due={}
 for dt in pd.DatetimeIndex(pd.to_datetime([x['date'] for x in daily if x['run']==r['run']])):
  ds=str(dt.date())
  if h and ds in a:due[a[ds]['payment']]=due.get(a[ds]['payment'],0)+h*a[ds]['cash']
  for k in list(due):
   if k<=ds:cc+=due.pop(k)
  for t in W[W.date==ds].itertuples():
   assert t.qty<=t.cap and t.qty%100==0 and t.side*(t.price-t.limit)<=1e-9;h+=t.side*t.qty;cc-=t.side*t.qty*t.price+t.fee;assert h==t.hold and abs(cc-t.cash_delta)<1e-7
  z=next(x for x in daily if x['run']==r['run'] and x['date']==ds);assert h==z['hold'] and abs(cc-z['cash_delta'])<1e-7 and abs(sum(due.values())-z['due'])<1e-7
 audit.append(dict(run=r['run'],verified=True,trades=len(W)))
pd.DataFrame(audit).to_csv(O/'independent_audit.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=len(dd),trades=len(L),settled=int(P.settled.sum()),collision_paths=int((P.collision>0).sum()),method='same native fixed historical 50k stock orders, actual ETF minute overlay compatibility only; no promise of fill or live priority cash'),indent=2));print(P.round(4).to_string(index=False),flush=True)

