from pathlib import Path
import sys,json,hashlib,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_etf_true_5m_20270102';O.mkdir(exist_ok=True);B=R/'dot_daily_breadth_etf_size_rotation_20270102';P=R/'dot_baostock_5m_etf_full_20270102'
protocol=dict(scope='same pre-defined actual daily breadth states and fixed 5/10 day clocks as report223, two capitals and two pressure cases; historical 2020-Jan to Aug6 2026 actual 1-minute bars aggregated into 5m true intervals, new 99 dates actual public 5m bars; no synthetic price or volume, not original stock strategy clock. State computed prior close, actual 09:40 to10:10 pessimistic high buy and low sell, 1% min preceding/current volume, half flow and extra 15bp stress cost; normal 5bp. Broker commission min5/.03%, no stamp ETF, integer lots, odd lot only full sell. No same-bar new purchase before proceeds; T+1, claims, actual split ceil. Realistic conservative simulation not actual fill guarantee.',quality='old actual 1m reconstructed (aggregation includes auction first). New real 5m matching daily close and volume/amount (1%), strict variant also daily high/low within 1 tick. Historical full-day quality quarantine is data-validation restriction not causal trading feature; separate sensitivity. Retry unchanged target if not executable, daily independent actual close for marks.',compare='same state cash/510300, opposite mapping and passive 300/500; preserve state clocks, no parameter optimization, early/recent/late 99 dates; compare actual 5m implementation with previous open proxy.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
codes=['510050','510300','510500'];F={c:ns['F'][c] for c in codes};bs=pd.read_csv(B/'states.csv');d=pd.DatetimeIndex(pd.to_datetime(bs.date));D=bs.date.tolist();state=D;assert len(D)==1697;start=65
S0=pd.read_csv(R/'dot_actual_size_cohort_divergence_etf_20270102/states.csv',dtype=str).set_index('date');Z=S0.to_dict('index');valid_date={x:True for x in Z};rr=np.array([F[c].reindex(d).adj.pct_change(20).to_numpy() for c in ['510300','510500']]).T;price_rank={day:int(np.argmax(rr[j])) for j,day in enumerate(D)}

grid=np.r_[575:691:5,785:901:5];assert len(grid)==48;mat={};qa=[];ok={}
AC=ns['AC'];AP=ns['AP'];acts={}
for c in codes:
 V=pq.ParquetFile(R/'dot_etf_expansion_20270102'/(c+'.parquet')).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();V=V[(V.timestamp>='2020-01-01')&(V.timestamp<'2026-08-07')].copy();V['date']=V.timestamp.dt.strftime('%Y-%m-%d');m=V.timestamp.dt.hour*60+V.timestamp.dt.minute;V['tick']=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5)
 L=V.groupby(['date','tick'],sort=True).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('turnover','sum')).reset_index();assert L.groupby('date').size().eq(48).all()
 sym='sh.'+c;T=pd.read_csv(P/(sym+'_local.csv'),dtype={'time':str});T=T[T.date>='2026-08-07'].copy();T['tick']=T.time.str[8:10].astype(int)*60+T.time.str[10:12].astype(int);assert T.groupby('date').size().eq(48).all()
 Q=pd.concat([L,T[L.columns]]).sort_values(['date','tick']);assert Q.date.drop_duplicates().tolist()==D and len(Q)==len(D)*48 and all(np.array_equal(v,grid) for v in Q.tick.to_numpy().reshape(-1,48));z=Q[['open','high','low','close','volume','amount']].to_numpy(float).reshape(-1,48,6);mat[c]=z
 daily=F[c].reindex(d);v=z[:,:,4].sum(1);amt=z[:,:,5].sum(1);ce=abs(z[:,-1,3]-daily.close.to_numpy());he=np.maximum(abs(z[:,:,1].max(1)-daily.high.to_numpy()),abs(z[:,:,2].min(1)-daily.low.to_numpy()));ve=abs(v/daily.volume.to_numpy()-1);ae=abs(amt/daily.amount.to_numpy()-1)
 regular=(ce<=.0011)&(ve<=.01)&(ae<=.01);strict=regular&(he<=.0011);ok[c]={'regular':regular,'strict':strict}
 for j,dt in enumerate(D):qa.append(dict(code=c,date=dt,source='1m_aggregated' if dt<'2026-08-07' else 'actual5m',close_err=ce[j],hl_err=he[j],volume_rel=ve[j],amount_rel=ae[j],regular=bool(regular[j]),strict=bool(strict[j])))
 a={}
 for q in AC[AC.code==c].itertuples():
  T0=AP[(AP.code==c)&(AP.date==q.reported)];assert len(T0)==1;v=T0.iloc[0];a[str(pd.Timestamp(q.effective).date())]=(float(q.cash),float(q.split),str(pd.Timestamp(v.payment).date()))
 for q in AP[(AP.code==c)&(AP.date>'2026-08-20')&(AP.date<='2026-12-31')].itertuples():
  assert q.split==1;a[q.date]=(float(q.cash),1.,q.payment)
 acts[c]=a
pd.DataFrame(qa).to_csv(O/'quality_by_date.csv',index=False)
def choose(s,policy):
 if policy=='passive300':return '510300'
 if s not in Z:return ''
 x=Z[s];a=int(x['raw_divergence']);b=int(x['selected']);p=int(x['price'])
 if policy=='divergence300':v=0 if a>=0 else -1
 elif policy=='repair300':v=0 if b>=0 else -1
 elif policy=='same_active_price':v=price_rank[s] if b>=0 else -1
 elif policy=='divergence':v=a
 elif policy=='repair':v=b
 elif policy=='price':v=p
 else:raise ValueError(policy)
 # Both-cohorts-broad is allocated to liquid main index 300 rather than split 2 positions at small capital.
 return '' if v<0 else '510500' if v==1 else '510300'
def validbar(c,j,m,quality):
 if not ok[c][quality][j]:return False
 x=mat[c][j,m];v=x[4];return bool(v>0 and x[0]>0 and x[3]>0 and x[2]-.002<=x[5]/v<=x[1]+.002 and x[2]<=x[1])
def dd(x):return float((x/np.maximum.accumulate(x)-1).min())
def fee(g,impact):return max(5.,g*.0003)+g*impact
summary=[];rows=[];orders=[];actions_audit=[];check=[]
for cap in [30000,50000]:
 for h,offset in [(5,0),(5,5),(5,-1),(12,0),(12,9),(12,-1),(20,0),(20,13),(20,-1)]:
  for label,flow,impact in [('normal',1.,.0005),('pressure',.5,.0015)]:
   for quality in ['regular']:
    for pol in ['divergence','repair','price','divergence300','repair300','same_active_price','passive300']:
     cash=float(cap);pos='';qty=0;target='';due={};last=float(cap);daily=[];nord=0;reject=0;mark_min=1e20;begin=len(orders);planned_exit=-1;next_entry=-1;previous_state=None
     for j in range(start+1,len(D)):
      date=D[j];s0=state[j-1]
      if pos and date in acts[pos]:
       gross,sp,pay=acts[pos][date];old=qty
       if gross:due[pay]=due.get(pay,0.)+qty*gross
       if sp!=1:assert pos=='510500' and date=='2022-08-29' and abs(sp-1.14539)<1e-10;qty=math.ceil(qty*sp-1e-8)
       actions_audit.append(dict(capital=cap,h=h,offset=offset,pressure=label,quality=quality,policy=pol,date=date,code=pos,old_qty=old,new_qty=qty,dividend=old*gross,pay=pay))
      for pay in list(due):
       if pay<=date:cash+=due.pop(pay)
      if pol=='passive300':target='510300'
      elif offset==-1:
       nowstate=Z[s0]['state'] if s0 in Z and valid_date.get(s0,False) else 'unknown'
       fresh=previous_state is not None and nowstate!=previous_state;previous_state=nowstate
       if j==planned_exit:target=''
       if fresh and nowstate!='unknown' and j>=next_entry:
        target=choose(s0,pol);planned_exit=j+h;next_entry=j+h+6
      elif j>=start+1+offset:
       cycle=(j-start-1-offset)%(h+6)
       if cycle==0:target=choose(s0,pol)
       elif cycle==h:target=''
      # Old positions can be sold; new positions may not be sold same day. Execute sell then purchase in a later 5m bar.
      opening_qty=qty;opening_pos=pos;buy_started=False;buy_complete=False;trade_attempt=bool(pos!=target)
      for m in range(1,8): # 09:40..10:10
       if pos and pos!=target:
        if not (validbar(pos,j,m-1,quality) and validbar(pos,j,m,quality)):reject+=1;continue
        prev=mat[pos][j,m-1];bar=mat[pos][j,m];maxqty=int(min(prev[4],bar[4])*flow*.01);n0=qty if qty<=maxqty else min(qty,(maxqty//100)*100)
        if n0<=0:reject+=1;continue
        assert pos==opening_pos and n0<=opening_qty;opening_qty-=n0;px=float(round(bar[2],3));assert bar[2]-.00051<=px<=bar[1]+.00051;g=n0*px;f=fee(g,impact);cash+=g-f;qty-=n0;nord+=1;orders.append(dict(capital=cap,h=h,offset=offset,pressure=label,quality=quality,policy=pol,date=date,state=s0,code=pos,side=-1,minute=int(grid[m]),qty=n0,price=px,fee=f,capacity=maxqty,cash_after=cash))
        if qty==0:pos=''
        continue
       if target and (not pos or (pos==target and buy_started and not buy_complete)):
        if not (validbar(target,j,m-1,quality) and validbar(target,j,m,quality)):reject+=1;continue
        prev=mat[target][j,m-1];bar=mat[target][j,m];maxqty=int(min(prev[4],bar[4])*flow*.01)//100*100;px=float(round(bar[1],3));assert bar[2]-.00051<=px<=bar[1]+.00051
        n0=min(int(cash/(100*px))*100,maxqty)
        while n0>0 and n0*px+fee(n0*px,impact)>cash+1e-8:n0-=100
        if n0<=0:
         if cash<100*px+fee(100*px,impact):buy_complete=True;break
         reject+=1;continue
        g=n0*px;f=fee(g,impact);cash-=g+f;qty+=n0;pos=target;buy_started=True;nord+=1;orders.append(dict(capital=cap,h=h,offset=offset,pressure=label,quality=quality,policy=pol,date=date,state=s0,code=pos,side=1,minute=int(grid[m]),qty=n0,price=px,fee=f,capacity=maxqty,cash_after=cash))
        if cash<100*px+fee(100*px,impact):buy_complete=True;break
       else:break
      assert cash>=-1e-6 and qty>=0 and ((qty==0)==(pos==''));nav=cash+sum(due.values())+(qty*float(F[pos].close.reindex(d).iloc[j]) if pos else 0);assert nav>0;mark_min=min(mark_min,cash);daily.append(dict(date=date,state=s0,target=target,pos=pos,qty=qty,cash=cash,due=sum(due.values()),nav=nav,ret=nav/last-1,orders=nord,reject=reject));last=nav
     Q=pd.DataFrame(daily);Q['capital']=cap;Q['h']=h;Q['offset']=offset;Q['pressure']=label;Q['quality']=quality;Q['policy']=pol;rows.append(Q);check.append(dict(capital=cap,h=h,offset=offset,pressure=label,quality=quality,policy=pol,orders=nord,actual_orders=len(orders)-begin,min_cash=mark_min,negative_cash_days=int((Q.cash< -1e-6).sum()),held_end=int(Q.qty.iloc[-1])))
     assert nord==len(orders)-begin
     for pe,T in [('all',Q),('early',Q[Q.date<'2024-01-01']),('recent',Q[(Q.date>='2024-01-01')&(Q.date<='2026-08-06')]),('late',Q[Q.date>'2026-08-06'])]:
      if T.empty:continue
      v=np.r_[1,np.cumprod(1+T.ret)];summary.append(dict(capital=cap,h=h,offset=offset,pressure=label,quality=quality,policy=pol,period=pe,days=len(T),net=v[-1]-1,annual=v[-1]**(252/len(T))-1,dd=dd(v),mean_cash=(T.cash/T.nav).mean(),orders=int(T.orders.iloc[-1]-(Q.orders.iloc[T.index[0]-1] if T.index[0]>0 else 0)),rejections=int(T.reject.iloc[-1]-(Q.reject.iloc[T.index[0]-1] if T.index[0]>0 else 0))))
    print('ETF actual 5m',cap,h,offset,label,quality,'complete',flush=True)
D0=pd.concat(rows,ignore_index=True);D0.to_csv(O/'daily_local.csv',index=False);S=pd.DataFrame(summary);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders_local.csv',index=False);pd.DataFrame(actions_audit).to_csv(O/'actions_audit.csv',index=False);pd.DataFrame(check).to_csv(O/'ledger_checks.csv',index=False)
out=[]
for key,V0 in D0.groupby(['capital','h','offset','pressure','quality']):
 Q=V0.pivot(index='date',columns='policy',values='ret');assert Q.notna().all().all()
 for pe,V in [('all',Q),('early',Q[Q.index<'2024-01-01']),('recent',Q[(Q.index>='2024-01-01')&(Q.index<='2026-08-06')]),('late',Q[Q.index>'2026-08-06'])]:
  monthly=np.log1p(V).groupby(V.index.str[:7]).sum()
  for arm,base in [('divergence','divergence300'),('repair','repair300'),('repair','same_active_price'),('repair','price'),('divergence','price')]:
   z=(monthly[arm]-monthly[base]).to_numpy();n0=len(z)
   if n0<4:continue
   b=3;rng=np.random.default_rng(20270102);ix=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=z[ix].sum(1);out.append(dict(capital=key[0],h=key[1],offset=key[2],pressure=key[3],quality=key[4],policy=arm,base=base,period=pe,months=n0,total=z.sum(),trim3=np.sort(z)[:-3].sum(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
pd.DataFrame(out).to_csv(O/'paired_month.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(rows),daily_rows=len(D0),orders=len(orders),actions=len(actions_audit),quality=pd.DataFrame(qa).groupby('source')[['regular','strict']].sum().to_dict('index')),indent=2));print(S[(S.period=='all')&(S.capital==50000)&(S.pressure=='pressure')&(S.policy.isin(['divergence','repair','price','repair300','same_active_price']))][['h','offset','policy','annual','dd','mean_cash','orders']].round(5).to_string(index=False),flush=True)
