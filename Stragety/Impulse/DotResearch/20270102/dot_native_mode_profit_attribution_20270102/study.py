from pathlib import Path
from collections import defaultdict,deque
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_mode_profit_attribution_20270102';O.mkdir(exist_ok=True);B=R/'dot_pulse_capital_replay_20270102';A=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str});acts={(x.code,x.date):x for x in A.itertuples()};raw=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');ci={c:k for k,c in enumerate(raw['codes'])};D=pd.DatetimeIndex(pd.to_datetime(raw['dates']));cal=pd.read_csv(R/'v64/data/calendar.csv').date.tolist();ix={d:k for k,d in enumerate(cal)};rows=[];audit=[]
for cap in [20000,30000,50000]:
 Q=pd.read_csv(B/str(cap)/'daily.csv');N=pd.read_csv(B/str(cap)/'minutes.csv');F=pd.read_csv(B/str(cap)/'fills.csv',dtype={'code':str});assert Q.day.tolist()==N.day.tolist();tape={d:x for d,x in F.groupby('date',sort=False)};lots=defaultdict(deque);episode=0;current=None;bonus_total=0.;netdiv=0.;buy_cost=0.;sell_fee=0.;sell_value=0.
 for a in N.itertuples():
  day=a.day;mode=a.mode
  if (mode=='dip' and a.left==11) or (mode=='jump' and a.left==2):episode+=1;current=(episode,mode,day)
  # Existing native 80% ordinary dividend; separate bonus nominal tax from issuer proof.
  for c,queue in list(lots.items()):
   z=acts.get((c,day))
   if z is None or not queue:continue
   for lot in queue:
    qty=lot['qty'];gross=qty*float(z.cash);lot['div']+=gross*.8;netdiv+=gross*.8
    new=qty*float(z.split);assert abs(new-round(new))<1e-7
    if c=='600570' and day=='2022-08-18':tax=(new-qty)*.2;lot['bonus_tax']+=tax;bonus_total+=tax
    lot['qty']=int(round(new))
  W=tape.get(day)
  if W is None:continue
  for x in W.itertuples():
   c=x.code;qty=int(x.qty);p=float(x.price);fee=float(x.fee)
   if qty>0:
    assert mode in ['dip','jump'] and current[1]==mode
    cost=qty*p+fee;buy_cost+=cost;lots[c].append(dict(qty=qty,cost=cost,div=0.,bonus_tax=0.,episode=current[0],entry_mode=mode,entry_date=current[2],buy_date=day))
   else:
    left=-qty;sell_fee+=fee;sell_value+=left*p
    while left:
     assert lots[c];l=lots[c][0];n=min(left,l['qty']);frac=n/l['qty'];cost=l['cost']*frac;div=l['div']*frac;tax=l['bonus_tax']*frac;exit_fee=fee*n/(-qty);value=n*p-exit_fee;profit=value-cost+div
     rows.append(dict(capital=cap,mode=l['entry_mode'],episode=l['episode'],entry_date=l['entry_date'],buy_date=l['buy_date'],exit_date=day,exit_mode=mode,qty=n,buy_cost=cost,exit_value=value,ordinary_dividend_net=div,stock_bonus_tax=tax,pnl=profit,corrected_pnl=profit-tax,hold_days=ix[day]-ix[l['buy_date']],closed=True))
     l['qty']-=n;l['cost']-=cost;l['div']-=div;l['bonus_tax']-=tax;left-=n
     if l['qty']==0:lots[c].popleft()
 # Mark actual closing positions; native latest August6 active dip is not falsely called realized.
 end=N.day.iloc[-1];j=D.get_loc(pd.Timestamp(end));open_value=0.
 for c,queue in lots.items():
  k=ci[('sh.' if c.startswith('6') else 'sz.')+c];p=round(float(raw['close'][j,k]),2);assert raw['valid'][j,k]
  for l in queue:
   qty=l['qty'];value=qty*p;profit=value-l['cost']+l['div'];open_value+=value;rows.append(dict(capital=cap,mode=l['entry_mode'],episode=l['episode'],entry_date=l['entry_date'],buy_date=l['buy_date'],exit_date=end,exit_mode='unrealized',qty=qty,buy_cost=l['cost'],exit_value=value,ordinary_dividend_net=l['div'],stock_bonus_tax=l['bonus_tax'],pnl=profit,corrected_pnl=profit-l['bonus_tax'],hold_days=ix[end]-ix[l['buy_date']],closed=False))
 V=pd.DataFrame([x for x in rows if x['capital']==cap]);assert abs(V.pnl.sum()-(float(Q.nav.iloc[-1])-cap))<1e-5 and abs(open_value-(Q.nav.iloc[-1]-Q.cash.iloc[-1]-Q.due.iloc[-1]))<1e-5 and abs(V.buy_cost.sum()-buy_cost)<1e-6,(cap,V.pnl.sum(),float(Q.nav.iloc[-1])-cap,open_value,Q.nav.iloc[-1]-Q.cash.iloc[-1]-Q.due.iloc[-1],V.buy_cost.sum(),buy_cost)
 audit.append(dict(capital=cap,pnl=V.pnl.sum(),base_pnl=float(Q.nav.iloc[-1])-cap,corrected_pnl=V.corrected_pnl.sum(),bonus_tax=bonus_total,open_value=open_value,ordinary_dividend_net=netdiv,buy_cost=buy_cost,sell_gross=sell_value,sell_fee=sell_fee))
P=pd.DataFrame(rows);P.to_csv(O/'lots_local.csv',index=False);Q=P.groupby(['capital','mode','episode','entry_date']).agg(lots=('qty','size'),buy_cost=('buy_cost','sum'),pnl=('pnl','sum'),corrected_pnl=('corrected_pnl','sum'),bonus_tax=('stock_bonus_tax','sum'),fully_closed=('closed','all'),max_hold_days=('hold_days','max')).reset_index();Q.to_csv(O/'episode_profit_aggregate.csv',index=False);out=[]
for (cap,mode),X in Q.groupby(['capital','mode']):
 for per,Y in [('all',X),('early',X[X.entry_date<'2024-01-01']),('recent',X[X.entry_date>='2024-01-01'])]+[(str(y),X[X.entry_date.str.startswith(str(y))]) for y in range(2021,2027)]:
  if Y.empty:continue
  out.append(dict(capital=cap,mode=mode,period=per,episodes=len(Y),closed=int(Y.fully_closed.sum()),buy_cost=Y.buy_cost.sum(),pnl=Y.pnl.sum(),corrected_pnl=Y.corrected_pnl.sum(),profit_over_cost=Y.pnl.sum()/Y.buy_cost.sum(),positive=(Y.pnl>0).sum(),negative=(Y.pnl<0).sum(),median_pnl=Y.pnl.median(),without_top3=Y.pnl.sort_values().iloc[:-3].sum() if len(Y)>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(audit).to_csv(O/'ledger_audit.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=3,lot_records=len(P),episodes=len(Q),method='FIFO original buy-mode and episode economic attribution, including exit day sales, net dividends and real open-position closing marks; bonus-tax correction separate; fixed historical realized/mark ledger not independent mode portfolio'),indent=2));print(S[S.period=='all'].round(4).to_string(index=False),flush=True)

