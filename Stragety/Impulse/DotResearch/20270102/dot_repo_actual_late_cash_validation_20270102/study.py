from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_actual_late_cash_validation_20270102';O.mkdir(exist_ok=True);U=R/'dot_repo_minute_source_20270102';N=R/'dot_ths_v312_late_round_20270102';M=json.loads((U/'source_manifest.json').read_text())
D=pd.read_csv(R/'dot_repo_cash_overlay_20270102/R001_daily.csv',index_col=0,parse_dates=[0]);dates=D.index;src=pd.read_csv(U/'daily_compare.csv',parse_dates=['date']);rawcash=pd.read_csv(N/'daily_aggregate.csv',dtype={'day':str})
ns={};p=R/'dot_etf_new_time_20270102/study.py';exec(compile(p.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf','exec'),ns);E=ns['F']['510300'].adj
# At today's stock close, known next trading-day threshold distance. No use of tomorrow actual quote.
safe=((.96*E.shift(9)/E-1)<-.02)&((1.025*E.shift(2)/E-1)>.02)
clock=pd.read_csv(R/'dot_ths_minute_probe_20270102/new_etf_trigger_audit.csv',parse_dates=['date']).set_index('date');extra=clock[clock.index>'2026-12-07'];assert len(extra)==18 and (extra.states_after=='cash:0').all() and (extra.raw=='none').all()
protocol=dict(method='use report99 predeclared actual completed 5/15min post-stock-close bar, next entire bar at rate >= lower limit plus real volume guard, integer 1000 and fees. Combine with verified new V312 3/5w actual end cash + official raw no-pulse post-settlement extension, no future selection. Repo safe2+multi-day with fee break-even vs positive only; same-day fee debit, locked principal, actual next two calendar trading days interest span; maturity on next morning or one trading day delay; do not claim real brokerage funds time.',source='verified public actual tail bars, prior report97 risk gate, native exact historical stock orders and cash. Last days lacking settlement calendar excluded.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
accounts={}
for capital in [30000,50000]:
 Q=rawcash[rawcash.capital==capital].copy();Q.index=pd.to_datetime(Q.day,format='%Y%m%d');Q=Q.drop(columns=['day']);assert Q.index[-1]==pd.Timestamp('2026-12-07') and Q.position_count.iloc[-1]==0 and Q.due.iloc[-1]==0
 for dt in extra.index:Q.loc[dt]=Q.iloc[-1]
 T=json.loads((N/f'stress_{capital}_base_local.json').read_text());floor={}
 for s in T:
  day=pd.Timestamp(s['day']);commit=sum(o['qty']*o['limit']+max(5,o['qty']*o['limit']*.0003)+o['qty']*o['limit']*.00152 for o in s['orders'].values() if o['side']==1 and o['start']==41)
  floor[day]=min(float(s['initial'])-commit,float(s['cash']))
 Q['cash_floor']=np.minimum(Q.cash,Q.cash.shift(1).fillna(capital))
 for dt,v in floor.items():Q.loc[dt,'cash_floor']=min(Q.loc[dt,'cash_floor'],v)
 accounts[capital]=Q
rows=[];details=[]
for e in M:
 c=e['code'];scale=e['scale'];p=U/f'{c}_{scale}.json';b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==e['sha256'];P=pd.DataFrame(json.loads(b));P.day=pd.to_datetime(P.day);P[['open','high','low','close','volume']]=P[['open','high','low','close','volume']].astype(float);P['date']=P.day.dt.normalize();P['minute']=P.day.dt.hour*60+P.day.dt.minute;valid=set(src[(src.code==c)&(src.scale==scale)].date);quote={}
 for day,Z in P.groupby('date'):
  if day not in valid:continue
  j=dates.get_loc(day)
  if j+2>=len(dates):continue
  post=Z[Z.minute>900].sort_values('minute');assert len(post)==30//scale;cur=post.iloc[0];nxt=post.iloc[1];quote[day]=dict(rate=float(cur.close),low=float(nxt.low),volume=float(nxt.volume),days=(dates[j+2]-dates[j+1]).days)
 for capital,Q in accounts.items():
  days=Q.index
  for gate in ['positive','safe2','safe2_multi']:
   for fraction in [.5,1.]:
    for fee,minfee in [(1e-5,0),(2e-5,0),(1e-5,5)]:
     for delay in [1,2]:
      for haircut in [.05,.20]:
       lock=[];ecash=0.;total_fee=0.;gross=0.;trades=0;collision=0;gapmax=0.;eligible=0;placed=0;daysint=0;principal=0.;run=f'{c}/{scale}/{capital}/{gate}/{fraction}/{fee}/{minfee}/{delay}/{haircut}'
       for i,day in enumerate(days):
        for due,a,interest in lock:
         if due<=i:ecash+=interest
        lock=[x for x in lock if x[0]>i];blocked=sum(x[1] for x in lock);floor=float(Q.loc[day,'cash_floor']);gap=max(0.,blocked-floor-ecash);gapmax=max(gapmax,gap);collision+=int(gap>1e-6)
        if gap>1e-6:break
        z=Q.loc[day];allow=day in quote and i+delay<len(days) and z['mode']=='cash' and z.position_count==0 and z.due==0 and (gate=='positive' or bool(safe.loc[day])) and (gate!='safe2_multi' or quote[day]['days']>=2)
        if not allow:continue
        eligible+=1;v=quote[day];avail=max(0.,float(z.cash)+ecash-blocked);a=int(max(0,avail*fraction-minfee)/(1000*(1+fee)))*1000
        if a<=0:continue
        f=max(a*fee,minfee);breakeven=f/a*365/v['days']*100;limit=float(math.ceil(max(breakeven+.05,v['rate']-haircut)*1000)/1000);place=v['rate']>=limit and a+f<=avail+1e-8;placed+=int(place);fill=place and v['low']>=limit and v['volume']*1000*.00001>=a
        if not fill:continue
        interest=a*limit/100*v['days']/365;assert interest>f;ecash-=f;lock.append((i+delay,a,interest));total_fee+=f;gross+=interest;trades+=1;daysint+=v['days'];principal+=a;details.append(dict(run=run,date=str(day.date()),due=str(days[i+delay].date()),principal=a,quote=v['rate'],limit=limit,actual_next_low=v['low'],volume=v['volume'],fee=f,interest=interest,net=interest-f,native_cash=float(z.cash),available_before=avail))
       if not collision:assert not lock and abs(ecash-(gross-total_fee))<1e-8
       rows.append(dict(run=run,code=c,scale=scale,capital=capital,gate=gate,fraction=fraction,fee=fee,minfee=minfee,delay=delay,haircut=haircut,eligible=eligible,placed=placed,trades=trades,principal=principal,interest_days=daysint,fees=total_fee,net=ecash if not collision else None,collision=collision,max_gap=gapmax))
P=pd.DataFrame(rows);P.to_csv(O/'summary.csv',index=False);Q=pd.DataFrame(details);Q.to_csv(O/'fill_aggregate.csv',index=False);S=P[(P.gate=='safe2_multi')&(P.fraction==1)&(P.fee==1e-5)&(P.haircut==.2)];(O/'result.json').write_text(json.dumps(dict(accounts=len(P),actual_fill_proxy_rows=len(Q),safe_accounts=int((P.gate=='safe2_multi').sum()),safe_collisions=int(P[P.gate=='safe2_multi'].collision.sum()),all_collisions=int(P.collision.sum()),actual_native_dates=len(accounts[50000]),source='actual tail bars and exact original late native fixed-order cash compatibility; hypothetical not brokerage-confirmed'),indent=2));print(S[['code','scale','capital','minfee','delay','eligible','trades','net','collision','max_gap']].round(4).to_string(index=False),flush=True)

