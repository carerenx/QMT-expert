from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,math,time,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_daily_breadth_etf_size_rotation_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='three long-established 510050/510300/510500 real raw daily ETFs, 2020-2026 actual public all-market breadth; same fixed 5d and 10d clocks with independent offsets; 3w/5w integer 100 shares, 5bp/15bp slippage, minimum 5 / .0003 commission; real fund cash/split dates, no same-day sell, no actual order; daily open model not minute execution',states='acute/recovery/broad expansion choose 510500; narrow bull choose 510050; range 510300; bear cash. Acute ETF10<-4% & b5<=20%, recovery previous5 minimum b5<=20% and current>=50% plus ETF5>0; expansion ETF20>0 & breadth20>=60%, narrow ETF20>0 & b20<=40%, bear ETF20<0 & b20<=40%. Predefined, no selection. Compare same state cash and 510300, reversed mapping, passive 300/500.',split='510500 official 2022-08-26 EOD split ratio 1.14539, effective next trading day 2022-08-29; ceil fractional shares per issuer, sell all odd lot only on complete exit; source https://www.sse.com.cn/disclosure/fund/announcement/c/new/2022-08-23/510500_20220823_1_aMMa3ZNB.pdf',trade='state known previous close; sell previous holding at next open first, buy target only if flat, using actual opening price and conservative assumed cost; each price within subsequent verified daily range or reject as no fill, if rejected retry unchanged target on later trading day. Do not use current-day total volume for sizing; previous20 amount known. Historical raw open execution only, not true brokerage proof.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (U/'result.json').exists():time.sleep(60)
ns={};s=(R/'dot_etf_new_time_20270102/study.py').read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0];exec(compile(s,'verified_etf_source','exec'),ns)
codes=['510050','510300','510500'];F={k:ns['F'][k] for k in codes};d=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in F.values()))));assert len(d)==1697
B=pd.read_csv(U/'daily_breadth_aggregate.csv',parse_dates=['date']);B=B[B.excluded_group==-1].set_index('date').reindex(d);b5=B.b5.to_numpy();b20=B.b20.to_numpy();mn=B.b5.shift(1).rolling(5,min_periods=5).min().to_numpy();E=F['510300'].reindex(d)
e5=E.adj.pct_change(5).to_numpy();e10=E.adj.pct_change(10).to_numpy();e20=E.adj.pct_change(20).to_numpy()
state=[]
for j in range(len(d)):
    if not np.isfinite([b5[j],b20[j],mn[j],e5[j],e10[j],e20[j]]).all():state.append('warmup');continue
    state.append('acute' if e10[j]<-.04 and b5[j]<=.2 else 'repair' if mn[j]<=.2 and b5[j]>=.5 and e5[j]>0 else 'expansion' if e20[j]>0 and b20[j]>=.6 else 'narrow' if e20[j]>0 and b20[j]<=.4 else 'bear' if e20[j]<0 and b20[j]<=.4 else 'range')
pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'),state=state,b5=b5,b20=b20,etf5=e5,etf10=e10,etf20=e20)).to_csv(O/'states.csv',index=False)
A=ns['AP'];AC=ns['AC'];actions={};refs={}
for c,V in F.items():
    a={}
    for x in AC[AC.code==c].itertuples():
        T=A[(A.code==c)&(A.date==x.reported)]
        assert len(T)==1
        q=T.iloc[0];a[pd.Timestamp(x.effective)]=(float(x.cash),float(x.split),pd.Timestamp(q.payment))
    for q in A[(A.code==c)&(A.date>'2026-08-20')&(A.date<='2026-12-31')].itertuples():
        assert q.split==1;a[pd.Timestamp(q.date)]=(float(q.cash),1.,pd.Timestamp(q.payment))
    actions[c]=a;C=V.close.to_numpy();ca=np.array([a.get(x,(0.,1.,None))[0] for x in V.index]);sp=np.array([a.get(x,(0.,1.,None))[1] for x in V.index]);ref=(np.r_[C[0],C[:-1]]-ca)/sp;refs[c]=pd.Series(ref,index=V.index).reindex(d).to_numpy()
    assert np.isfinite(refs[c]).all()
def choose(s,policy):
    if policy in ['passive300','passive500']:return '510300' if policy=='passive300' else '510500'
    if s=='bear':return ''
    if policy=='same300':return '510300'
    if s in ['acute','repair','expansion']:return '510500' if policy=='rotation' else '510050'
    if s=='narrow':return '510050' if policy=='rotation' else '510500'
    return '510300'
def fee(value):return max(5.,value*.0003)
def price(c,j,side,slip):
    row=F[c].loc[d[j]];p=float(row.open);ref=refs[c][j]
    if not np.isfinite([p,ref,row.low,row.high]).all() or p<=0 or ref<=0 or abs(p/ref-1)>.095 or not np.isfinite(row.liq) or row.liq<1e8:return None
    px=(math.ceil(p*(1+slip)*1000-1e-8) if side>0 else math.floor(p*(1-slip)*1000+1e-8))/1000
    # Post-hoc fill validation: an assumed worse price outside actual full-day range is rejected rather than invented.
    if px<row.low-.0001 or px>row.high+.0001:return None
    return px
def dd(x):return (x/np.maximum.accumulate(x)-1).min()
rows=[];summ=[];orders=[];actions_audit=[]
start=next(i for i,z in enumerate(state) if z!='warmup' and i>=65)
for cap in [30000,50000]:
 for h,offset in [(5,0),(5,2),(10,0),(10,5)]:
  for label,slip in [('normal',.0005),('pressure',.0015)]:
   for pol in ['rotation','same300','reverse','passive300','passive500']:
    cash=float(cap);pos='';qty=0;target='';due={};last=cap;daily=[];rejections=0;ordercnt=0
    for j in range(start+1,len(d)):
     dt=d[j];s0=state[j-1];changed=False
     if pos and dt in actions[pos]:
        gross,sp,pay=actions[pos][dt];old=qty
        if gross:due[pay]=due.get(pay,0.)+qty*gross
        if sp!=1:assert pos=='510500' and dt==pd.Timestamp('2022-08-29') and abs(sp-1.14539)<1e-10;qty=math.ceil(qty*sp-1e-8)
        actions_audit.append(dict(capital=cap,h=h,offset=offset,pressure=label,policy=pol,date=str(dt.date()),code=pos,old_qty=old,new_qty=qty,dividend=old*gross,pay=str(pay.date())))
     for pay in list(due):
        if pay<=dt:cash+=due.pop(pay)
     if j==start+1+offset or (j>start+1+offset and (j-start-1-offset)%h==0):
        target=choose(s0,pol)
     if pos and pos!=target:
        px=price(pos,j,-1,slip)
        if px is not None:
           g=qty*px;f=fee(g);cash+=g-f;orders.append(dict(capital=cap,h=h,offset=offset,pressure=label,policy=pol,date=str(dt.date()),state=s0,code=pos,side=-1,qty=qty,price=px,fee=f));pos='';qty=0;ordercnt+=1
        else:rejections+=1
     if target and not pos:
        px=price(target,j,1,slip)
        if px is not None:
           n0=int(cash/(100*px))*100
           while n0>0 and n0*px+fee(n0*px)>cash+1e-8:n0-=100
           if n0>0:
              g=n0*px;f=fee(g);cash-=g+f;qty=n0;pos=target;ordercnt+=1;orders.append(dict(capital=cap,h=h,offset=offset,pressure=label,policy=pol,date=str(dt.date()),state=s0,code=pos,side=1,qty=qty,price=px,fee=f))
        else:rejections+=1
     assert cash>=-1e-8 and qty>=0 and ((qty==0)==(pos==''));nav=cash+sum(due.values())+(qty*float(F[pos].loc[dt,'close']) if pos else 0)
     assert nav>0;daily.append(dict(date=str(dt.date()),state=s0,target=target,pos=pos,qty=qty,cash=cash,nav=nav,due=sum(due.values()),ret=nav/last-1,order_count=ordercnt,rejections=rejections));last=nav
    Q=pd.DataFrame(daily);Q['capital']=cap;Q['h']=h;Q['offset']=offset;Q['pressure']=label;Q['policy']=pol;rows.append(Q)
    for pe,T in [('all',Q),('early',Q[Q.date<'2024-01-01']),('recent',Q[(Q.date>='2024-01-01')&(Q.date<='2026-08-06')]),('late',Q[Q.date>'2026-08-06'])]:
       if T.empty:continue
       v=np.r_[1,np.cumprod(1+T.ret)];summ.append(dict(capital=cap,h=h,offset=offset,pressure=label,policy=pol,period=pe,days=len(T),net=v[-1]-1,annual=v[-1]**(252/len(T))-1,dd=dd(v),mean_cash=(T.cash/T.nav).mean(),orders=int(T.order_count.iloc[-1]-(Q.order_count.iloc[T.index[0]-1] if T.index[0]>0 else 0)),rejections=int(T.rejections.iloc[-1]-(Q.rejections.iloc[T.index[0]-1] if T.index[0]>0 else 0))))
D=pd.concat(rows,ignore_index=True);D.to_csv(O/'daily_local.csv',index=False);S=pd.DataFrame(summ);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders_local.csv',index=False);pd.DataFrame(actions_audit).to_csv(O/'actions_audit.csv',index=False)
# Same clock/cost paired monthly log return, date-level paired and remove best three month differences.
out=[]
for key,Z in D.groupby(['capital','h','offset','pressure']):
 P=Z.pivot(index='date',columns='policy',values='ret');assert P.notna().all().all()
 for pe,Q in [('all',P),('early',P[P.index<'2024-01-01']),('recent',P[(P.index>='2024-01-01')&(P.index<='2026-08-06')]),('late',P[P.index>'2026-08-06'])]:
  monthly=np.log1p(Q).groupby(Q.index.str[:7]).sum();z=(monthly.rotation-monthly.same300).to_numpy();n0=len(z)
  for b in [1,3]:
   if n0<4:continue
   rng=np.random.default_rng(20270102);ix=((rng.integers(0,n0,size=(10000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(10000,-1)[:,:n0];v=z[ix].sum(1);out.append(dict(capital=key[0],h=key[1],offset=key[2],pressure=key[3],period=pe,months=n0,block=b,total=z.sum(),trim3=np.sort(z)[:-3].sum(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
pd.DataFrame(out).to_csv(O/'paired_month.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'daily_breadth_aggregate.csv').read_bytes()).hexdigest(),accounts=len(rows),daily_rows=len(D),orders=len(orders),actions=len(actions_audit),state_counts=pd.Series(state).value_counts().to_dict()),indent=2));print(S[(S.period=='all')&(S.capital==50000)&(S.pressure=='normal')].round(4).to_string(index=False),flush=True)

