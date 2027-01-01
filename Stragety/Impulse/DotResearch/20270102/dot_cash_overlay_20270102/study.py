from pathlib import Path
import sys,json,math,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cash_overlay_20270102';O.mkdir(exist_ok=True)
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
d0=pd.read_csv(R/'v193/original/strict/daily.csv').set_index('day');s=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day')
D=d0.join(s,how='inner',rsuffix='_s');assert len(D)==len(s)
# Compute today's required morning change based solely on adjusted prior closing values and previous known sessions.
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);p=pq.ParquetFile(R/'v64/data/510300.pq').read(columns=['timestamp','close']).to_pandas().close.to_numpy().reshape(-1,241)
aa=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str});ca=np.zeros(len(days));sp=np.ones(len(days))
for a in aa[aa.code=='510300'].itertuples():j=days.get_loc(a.date);ca[j]=a.cash;sp[j]=a.split
ref=(np.r_[p[0,-1],p[:-1,-1]]-ca)/sp;adj=np.cumprod(p[:,-1]/ref);ten=np.r_[adj[0],adj[:-1]]/ref*p[:,30]
xx=pd.DataFrame({'adj':adj,'ten':ten},index=days.strftime('%Y-%m-%d'));xx['b10']=xx.adj.shift(1)/xx.adj.shift(10);xx['b3']=xx.adj.shift(1)/xx.adj.shift(3);xx['need_dip']=.96/xx.b10-1;xx['need_jump']=1.025/xx.b3-1;xx['morning']=xx.ten/xx.adj.shift(1)-1;xx['r10']=xx.ten/xx.adj.shift(10)-1;xx['r3']=xx.ten/xx.adj.shift(3)-1
D=D.join(xx);assert ((D.r10<-.04)==D.raw_dip).all() and ((D.r3>.025)==D.raw_jump).all()
settled=(abs(D.cash-D.nav)<1e-5)&(D.due==0)&(D.stranded==0)&(D.targets==0)
D['prior_flat']=settled.shift(1,fill_value=False);D['priorcash']=D.cash.shift(1);D['priornav']=D.nav.shift(1);D['first_pulse']=D.prior_flat&D.original_active
D['spent']=np.where(D.prior_flat,np.maximum(0,D.priorcash-D.cash),0);D['safe2']=D.prior_flat&(D.need_dip<-.02)&(D.need_jump>.02)
# 50k original account grows over historical time: actual observed previous cash, not theoretical scaled order.
P=R/'dot_cross_asset_20270102';meta=json.loads((P/'sources.json').read_text(encoding='utf8'))
B={};act={}
for code in ['511010','511260']:
 rows=json.loads((P/f'{code}_daily.json').read_text());q=pd.DataFrame([[x[0],float(x[1]),float(x[2]),float(x[5])*100] for x in rows],columns=['day','open','close','volume']).set_index('day');B[code]=q.reindex(D.index)
 act[code]={}
 for r in next(x['tables'] for x in meta if x['code']==code)[0][1:]:
  if r[2] in D.index:
   val=float(r[3].split('现金')[1].split('元')[0])/10;act[code][r[2]]=(val,r[4])
D.to_csv(O/'cash_calendar.csv')
coll=[];summ=[];ledger=[]
for code,q in B.items():
 for scope in ['unbuffered','safe2']:
  flag=D.prior_flat if scope=='unbuffered' else D.safe2
  for fraction in [.25,.50,1.]:
   # Hypothetical purchase at actual opening quote, capacity board lot. This is not a known 10:00 sale price.
   for per,ix in [('early',D.index<'2024-01-01'),('recent',D.index>='2024-01-01'),('all',np.ones(len(D),bool))]:
    T=D.loc[ix];f=flag.loc[T.index];px=q.open.loc[T.index]
    lot=np.floor(np.maximum(T.priorcash,0)*fraction/px/100)*100
    locked=lot*px;invest=f&(lot>=100);collision=invest&T.first_pulse
    short=np.maximum(0,T.spent-(T.priorcash-locked));short=np.where(collision,short,0)
    for day,fl in collision.items():
     if not fl:continue
     row=T.loc[day];coll.append(dict(code=code,scope=scope,fraction=fraction,period=per,day=day,mode='dip' if row.raw_dip else 'jump' if row.raw_jump else 'other',cash=row.priorcash,spent=row.spent,locked=locked.loc[day],shortfall=float(short[list(T.index).index(day)]),need_dip=row.need_dip,need_jump=row.need_jump,morning=row.morning))
    summ.append(dict(code=code,scope=scope,fraction=fraction,period=per,days=len(T),predicted=int(f.sum()),invest=int(invest.sum()),first_pulse=int(T.first_pulse.sum()),collision=int(collision.sum()),shortfall_days=int((short>0).sum()),shortfall_mean=float(np.sum(short)/max(1,int((short>0).sum()))),shortfall_max=float(np.max(short)),locked_mean=float(locked[invest].mean()) if invest.any() else 0))
   # Standalone sleeve episodes: not additive with core nav; mark ideal collision assigned open or delayed next open.
   for bound in ['ideal_open','next_open']:
    held=0;buy=0.;fee=0.;cashdiv=0.;start='';pending=False;prev=None
    for j,day in enumerate(D.index):
     row=D.loc[day];price=q.loc[day,'open'];allowed=bool(flag.loc[day]);collision=bool(row.first_pulse)
     if held and day in act[code]:cashdiv+=held*act[code][day][0]
     # At start, known previous end safety and previously observed collision. Ideal open exit on unexpected current signal
     # is an unachievable explicitly optimistic bound, not live strategy.
     close=held and (pending or not allowed or (bound=='ideal_open' and collision))
     if close:
      v=held*price*(1-.0005);cost=max(5,v*.0003);ledger.append(dict(code=code,scope=scope,fraction=fraction,bound=bound,start=start,end=day,buy=buy,sell=v,div=cashdiv,fees=fee+cost,pnl=v-buy+cashdiv-fee-cost,collision_exit=bool(collision or pending),held=held))
      held=0;cashdiv=0;pending=False
     if held==0 and allowed and not (bound=='ideal_open' and collision):
      # no future pulse knowledge in delayed-bound purchase. Budget based on orig prior cash.
      pbuy=price*(1+.0005);n=int(max(0,row.priorcash*fraction-5)/(pbuy*1.0003)//100)*100
      if n>=100:held=n;buy=n*pbuy;fee=max(5,buy*.0003);start=day
     if held and collision:pending=True
    if held:
     day=D.index[-1];price=q.loc[day,'close'];v=held*price*(1-.0005);cost=max(5,v*.0003);ledger.append(dict(code=code,scope=scope,fraction=fraction,bound=bound,start=start,end=day,buy=buy,sell=v,div=cashdiv,fees=fee+cost,pnl=v-buy+cashdiv-fee-cost,collision_exit=pending,held=held))
S=pd.DataFrame(summ);C=pd.DataFrame(coll);L=pd.DataFrame(ledger);S.to_csv(O/'collision_summary.csv',index=False);C.to_csv(O/'collision_dates.csv',index=False);L.to_csv(O/'sleeve_episodes.csv',index=False)
Q=L.groupby(['code','scope','fraction','bound']).agg(episodes=('pnl','size'),pnl=('pnl','sum'),capital=('buy','sum'),fees=('fees','sum'),collision_exits=('collision_exit','sum')).reset_index();Q['return_on_episode_capital']=Q.pnl/Q.capital;Q.to_csv(O/'sleeve_summary.csv',index=False)
print('priorflat',D.prior_flat.sum(),'firstpulse',D.first_pulse.sum(),'safe2',D.safe2.sum(),flush=True);print(S.query("period=='all'").to_string(index=False));print(Q.to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(prior_flat=int(D.prior_flat.sum()),safe2=int(D.safe2.sum()),first_pulses=int(D.first_pulse.sum()),safe2_pulses=int((D.safe2&D.first_pulse).sum()),baseline_days=len(D)),indent=2),encoding='utf8')
