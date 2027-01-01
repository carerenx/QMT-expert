from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_holiday_market_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_etf_expansion_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
man=json.loads((U/'source.json').read_text());act=pd.read_csv(U/'actions_effective.csv',dtype={'code':str});S=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day')
cal=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));gaps=np.diff(cal.to_numpy()).astype('timedelta64[D]').astype(int);events=[]
# Predetermined public exchange closure duration >=4 calendar days vs ordinary 3-calendar-day weekend.
for j,g in enumerate(gaps):
 if g not in [3] and g<4:continue
 for name,entry,exit in [('before_closure',j,j+1),('after_closure3',j+1,j+4)]:
  if exit>=len(cal):continue
  events.append(dict(date=str(cal[j].date()),kind='holiday' if g>=4 else 'weekend',gap=int(g),mode=name,entry=str(cal[entry].date()),exit=str(cal[exit].date())))
E=pd.DataFrame(events);E.to_csv(O/'calendar_events.csv',index=False)
def tick(p):return math.floor(p*1000+1e-8)/1000
def tickup(p):return math.ceil(p*1000-1e-8)/1000
def match_buy(b,i,pressure,capital):
 # Quote from 10:08 complete, submit 10:11; only future bar with whole high <= limit and capacity. No future price used in order.
 quote=b[i,38,3];lim=tick(quote*1.001);costrate=.0003+(.001 if pressure else .0005);need=int((capital-5)/(lim*(1+costrate))/100)*100
 if need<100 or b[i,38,4]<=0:return None
 fee=max(5,need*lim*.0003)+need*lim*(.001 if pressure else .0005)
 while need>=100 and need*lim+fee>capital+1e-9:
  need-=100;fee=max(5,need*lim*.0003)+need*lim*(.001 if pressure else .0005)
 for t in range(41,52):
  q=b[i,t];cap=.0025 if pressure else .01
  if q[4]>0 and int(q[4]*cap)>=need and q[1]<=lim+1e-9:return need,lim,fee,t
 return None
def match_sell(b,i,n,pressure):
 quote=b[i,37,3];lim=tickup(quote*.999);rate=.001 if pressure else .0005
 if b[i,37,4]<=0:return None
 for t in range(40,51):
  q=b[i,t];cap=.0025 if pressure else .01
  if q[4]>0 and int(q[4]*cap)>=n and q[2]>=lim-1e-9:
   fee=max(5,n*lim*.0003)+n*lim*rate;return lim,fee,t
 return None
rows=[]
for x in man['files']:
 c=Path(x['path']).stem;p=U/(c+'.parquet');assert hashlib.sha256(p.read_bytes()).hexdigest()==x['lfs']['oid'];T=pq.ParquetFile(p).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T=T[T.timestamp>='2020-01-01'];ts=pd.DatetimeIndex(T.timestamp);d=ts.normalize().unique();assert (d.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(d)),unit='m')).equals(ts);B=T[['open','high','low','close','volume','turnover']].to_numpy(float).reshape(-1,241,6)
 cashact=np.zeros(len(d));split=np.ones(len(d))
 for a in act[act.code==c].itertuples():
  if pd.Timestamp(a.effective) in d:
   j=d.get_loc(pd.Timestamp(a.effective));cashact[j]=a.cash;split[j]=a.split
 ref=(np.r_[B[0,-1,3],B[:-1,-1,3]]-cashact)/split;adj=np.cumprod(B[:,-1,3]/ref);rr=pd.Series(adj,index=d).pct_change(20);liq=pd.Series(B[:,:,5].sum(1),index=d).rolling(20).median().shift(1)
 for ev in E.itertuples():
  en=pd.Timestamp(ev.entry);ex=pd.Timestamp(ev.exit)
  if en not in d or ex not in d:continue
  i=d.get_loc(en);j=d.get_loc(ex)
  if i<21 or not np.isfinite(rr.iloc[i-1]) or liq.iloc[i]<1e8:continue
  trend='up' if rr.iloc[i-1]>0 else 'down'
  for pressure in [False,True]:
   cap=50000.;buy=match_buy(B,i,pressure,cap);settled=True;net=0.;fee=0.;n=0;div=0.;exit0=j;buyt=-1;sellt=-1
   if buy:
    n,px,fee,buyt=buy;balance=cap-n*px-fee
    for k in range(i+1,min(j+5,len(d)-1)+1):
     if cashact[k]:div+=n*cashact[k] # economic entitlement; no reinvestment
     if split[k]!=1:n=math.floor(n*split[k]+1e-8)
     if k<j:continue
     sell=match_sell(B,k,n,pressure)
     if sell:
      p1,f1,sellt=sell;fee+=f1;net=(balance+div+n*p1-f1)/cap-1;exit0=k;break
    else:
     exit0=min(j+5,len(d)-1);settled=False;net=(balance+div+n*B[exit0,-1,3])/cap-1
   rows.append(dict(code=c,date=ev.date,entry=ev.entry,exit=ev.exit,mode=ev.mode,kind=ev.kind,gap=ev.gap,trend=trend,pressure=pressure,net=net,entered=bool(buy),settled=settled,actual_exit=str(d[exit0].date()),entry_minute=buyt,exit_minute=sellt,fees=fee,dividend=div))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False)
out=[]
for mode,W in P.groupby('mode'):
 for press,V in W.groupby('pressure'):
  for scope,G in [('all_assets',V),('510300',V[V.code=='510300'])]:
   for per,A in [('early',G[G.date<'2024-01-01']),('recent',G[G.date>='2024-01-01']),('all',G)]:
    for st,H in [('all',A)]+list(A.groupby('trend')):
     Z=H.groupby(['date','kind']).agg(net=('net','mean'),entered=('entered','mean'),settled=('settled','mean')).reset_index();holiday=Z[Z.kind=='holiday'];week=Z[Z.kind=='weekend']
     if holiday.empty:continue
     # Match by same year-quarter and direction (direction condition already explicit); no future winners.
     Z['q']=pd.to_datetime(Z.date).dt.to_period('Q');control=Z[Z.kind=='weekend'].groupby('q').net.mean();H0=Z[Z.kind=='holiday'].copy();H0['control']=H0.q.map(control);D=H0.dropna(subset=['control']);delta=D.net-D.control
     out.append(dict(mode=mode,pressure=press,scope=scope,period=per,trend=st,holidays=len(holiday),weekends=len(week),holiday_net=holiday.net.mean(),weekend_net=week.net.mean(),matched=len(D),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,holiday_trim3=np.sort(holiday.net)[:-3].mean() if len(holiday)>3 else np.nan,entered=holiday.entered.mean(),settled=holiday.settled.mean()))
S0=pd.DataFrame(out);S0.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(calendar_cases=len(E),paths=len(P),holiday_dates=int(P[P.kind=='holiday'].date.nunique()),weekend_dates=int(P[P.kind=='weekend'].date.nunique()),actual_start=str(P.entry.min()),actual_end=str(P.exit.max()),method='true one-minute raw 7 ETF, full-bar conservative limit, round lots, costs, 10-minute residual and delayed exits'),indent=2));print(S0.query("period=='all' and trend=='all'").to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

