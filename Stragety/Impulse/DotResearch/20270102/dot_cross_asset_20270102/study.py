from pathlib import Path
import sys,json,math,re,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');NEW=R/'dot_etf_new_time_20270102';O=R/'dot_cross_asset_20270102'
s=(NEW/'study.py').read_text(encoding='utf8').split("common=pd.DatetimeIndex")[0];exec(compile(s,'verified_equity_daily_reader','exec'),globals());O=R/'dot_cross_asset_20270102'
prices={};actions={};aud=[];ar=[]
EQ={'510300','510500'}
# Original reconstructed daily equity DFs and known historical corporate actions.
for c in EQ:
 d=F[c].copy()
 a=AC[AC.code==c].copy()
 a['payment']=[AP[(AP.code==c)&(AP.date==x.reported)].payment.iloc[0] for x in a.itertuples()]
 late=AP[(AP.code==c)&(AP.date>'2026-08-20')&(AP.date<='2026-12-31')]
 aa=[dict(date=x.effective,cash=x.cash,split=x.split,payment=x.payment) for x in a.itertuples()]
 aa.extend(dict(date=x.date,cash=x.cash,split=x.split,payment=x.payment) for x in late.itertuples())
 actions[c]={z['date']:z for z in aa};prices[c]=d
meta=json.loads((O/'sources.json').read_text(encoding='utf8'))
for source in meta:
 c=source['code'];raw=json.loads((O/f'{c}_daily.json').read_text());d=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in raw],columns=['date','open','close','high','low','volume','amount']).set_index('date');d.index=pd.to_datetime(d.index);d.volume*=100
 assert len(d)==1697 and d.index.is_unique and (d.open>0).all() and (d.low<=d[['open','close']].min(axis=1)+1e-7).all() and (d.high>=d[['open','close']].max(axis=1)-1e-7).all()
 ca=np.zeros(len(d));sp=np.ones(len(d));actions[c]={}
 for table in source['tables']:
  for r in table[1:]:
   if len(r)==5 and re.fullmatch(r'20[12]\d-\d\d-\d\d',r[2]) and r[2]>='2020-01-01':
    amount=float(re.search(r'现金([\d.]+)元',r[3]).group(1))/10;j=d.index.get_loc(r[2]);ca[j]=amount;actions[c][r[2]]=dict(date=r[2],cash=amount,split=1.,payment=r[4])
   elif len(r)==4 and re.fullmatch(r'20[12]\d-\d\d-\d\d',r[1]) and r[1]>='2020-01-01':
    assert c=='159934' and r[1]=='2025-09-19'
    j=d.index.get_loc('2025-09-22');sp[j]=float(r[3].split(':')[-1]);actions[c]['2025-09-22']=dict(date='2025-09-22',cash=0.,split=sp[j],payment='2025-09-22');assert abs(d.open.iloc[j]/d.close.iloc[j-1]*sp[j]-1)<.03
 ref=(np.r_[d.close.iloc[0],d.close.to_numpy()[:-1]]-ca)/sp
 d['adj']=np.cumprod(d.close.to_numpy()/ref)
 d['liq']=d.amount.rolling(20).median().shift(1)
 nav=json.loads((O/f'{c}_nav.json').read_text());N=pd.DataFrame(nav);N['date']=pd.to_datetime(N.x,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None).dt.normalize();N=N.set_index('date')
 q=pd.DataFrame(dict(price=d.adj.pct_change(),raw=d.close.pct_change())).join(N[['equityReturn','y']],how='inner');q=q.dropna();nret=q.equityReturn/100
 diff=q.price-nret
 aud.append(dict(code=c,overlap=len(q),price_nav_corr=float(q.price.corr(nret)),median_abs_diff=float(abs(diff).median()),p95_abs_diff=float(abs(diff).quantile(.95)),max_abs_diff=float(abs(diff).max()),price_return=d.adj.iloc[-1]/d.adj.iloc[0]-1,nav_reported_compound=float(np.prod(1+nret)-1),liquidity_median=float(d.amount.median()),min_price=float(d.close.min()),max_price=float(d.close.max()),actions=len(actions[c])))
 # NAV vs trade price can differ, reject glaring unexplained quote errors; not exact price verification.
 assert q.price.corr(nret)>.4,(c,q.price.corr(nret))
 for a in actions[c].values():ar.append(dict(code=c,**a,source=source['action_source']))
 prices[c]=d
pd.DataFrame(aud).to_csv(O/'audit.csv',index=False);pd.DataFrame(ar).to_csv(O/'actions.csv',index=False);print(pd.DataFrame(aud).to_string(index=False),flush=True)
# 7-equity market state, known at prior day close.
common=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in list(F.values())+list(prices.values())))))
cl=pd.DataFrame({c:F[c].adj for c in F}).reindex(common);er=cl.pct_change(60);b=list(cl.columns).index('510300')
states=[];state_by={}
for j,d in enumerate(common):
 if j<61:continue
 r=er.iloc[j-1].to_numpy();st='bull' if r[b]>0 and (r>0).sum()>=5 else 'bear' if r[b]<0 and (r>0).sum()<=2 else 'mixed'
 states.append(dict(date=str(d.date()),j=j,state=st,breadth=int((r>0).sum()),etf60=r[b]));state_by[j]=st
pd.DataFrame(states).to_csv(O/'states.csv',index=False)
# Continuous simulated held lots, dividends due, earlier open orders as price+cost proxies.
rows=[];orders=[];names=['dynamic','dynamic_trend','static30','static30_trend','static60','static_equal','equity','equity_trend']
maps={'bull':[.6,.2,.2],'mixed':[.3,.4,.3],'bear':[.1,.6,.3]}
for basket,cs in [('A',['510300','511010','518880']),('B',['510500','511260','159934'])]:
 O0=np.stack([prices[c].loc[common,'open'].to_numpy() for c in cs],axis=1);C0=np.stack([prices[c].loc[common,'close'].to_numpy() for c in cs],axis=1);L=np.stack([prices[c].loc[common,'liq'].to_numpy() for c in cs],axis=1);RR=np.stack([prices[c].adj.pct_change(60).reindex(common).to_numpy() for c in cs],axis=1)
 for clock in [0,5]:
  for cap in [50000,200000]:
   for stress in [False,True]:
    slip=.0015 if stress else .0005
    for pol in names:
     hold=np.zeros(3,dtype=int);cash=float(cap);due={};oldnav=cap;peak=cap
     for j in range(61,len(common)):
      d=common[j];ds=str(d.date());st=state_by[j]
      for k,c in enumerate(cs):
       a=actions[c].get(ds)
       if hold[k] and a:
        if a['cash']:due[a['payment']]=due.get(a['payment'],0)+hold[k]*a['cash']
        if a['split']!=1:hold[k]=int(math.ceil(hold[k]*a['split']-1e-10))
      for pay in list(due):
       if pay<=ds:cash+=due.pop(pay)
      v=cash+float(hold@O0[j])+sum(due.values());dailyturn=0.;fees=0.
      if (j-61-clock)%10==0:
       if pol.startswith('dynamic'):w=np.array(maps[st])
       elif pol.startswith('static30'):w=np.array([.3,.4,.3])
       elif pol=='static60':w=np.array([.6,.2,.2])
       elif pol=='static_equal':w=np.ones(3)/3
       else:w=np.array([1.,0.,0.])
       if pol.endswith('trend'):w=w*(RR[j-1]>0)
       # Require reasonable prior turnover (>1e6) for order decisions, never use today's volume.
       tradable=L[j-1]>=1e6
       qty=np.maximum(0,np.floor(v*w/O0[j]/100).astype(int)*100);qty=np.where(tradable,qty,hold)
       for k,c in enumerate(cs):
        n=max(0,hold[k]-qty[k])
        if n:
         p=math.floor(O0[j,k]*(1-slip)*1000+1e-9)/1000;gross=n*p;fee=max(5,gross*.0003);cash+=gross-fee;hold[k]-=n;dailyturn+=gross;fees+=fee
         orders.append(dict(basket=basket,clock=clock,capital=cap,stress=stress,policy=pol,date=ds,code=c,side='sell',qty=n,price=p,fee=fee))
       # deterministic category ordering: allocate larger notional gaps first.
       for k in sorted(range(3),key=lambda k:-(qty[k]-hold[k])*O0[j,k]):
        n=max(0,qty[k]-hold[k]);c=cs[k];p=math.ceil(O0[j,k]*(1+slip)*1000-1e-9)/1000
        n=min(n,int(max(0,cash-5)/(p*1.0003)//100)*100)
        if n>0:
         gross=n*p;fee=max(5,gross*.0003)
         while n>0 and gross+fee>cash+1e-8:n-=100;gross=n*p;fee=max(5,gross*.0003)
         if n>0:
          cash-=gross+fee;hold[k]+=n;dailyturn+=gross;fees+=fee
          orders.append(dict(basket=basket,clock=clock,capital=cap,stress=stress,policy=pol,date=ds,code=c,side='buy',qty=n,price=p,fee=fee))
      assert cash>=-1e-6 and (hold>=0).all()
      nav=cash+float(hold@C0[j])+sum(due.values());rr=nav/oldnav-1;oldnav=nav;peak=max(peak,nav)
      rows.append(dict(basket=basket,clock=clock,capital=cap,stress=stress,policy=pol,date=ds,state=st,ret=rr,nav=nav,cash=cash,due=sum(due.values()),equity=hold[0]*C0[j,0]/nav,bond=hold[1]*C0[j,1]/nav,gold=hold[2]*C0[j,2]/nav,turn=dailyturn,fees=fees))
P=pd.DataFrame(rows);P.to_csv(O/'daily_paths.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False)
out=[]
keys=['basket','clock','capital','stress']
for kk,W in P.groupby(keys):
 for period,V in [('early',W[W.date<'2024-01-01']),('old_recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-20')]),('new',W[W.date>'2026-08-20']),('all',W)]:
  static=V[V.policy=='static30'].set_index('date').ret
  for p,X in V.groupby('policy'):
   X=X.sort_values('date');rr=X.ret.to_numpy();nav=np.r_[1,np.cumprod(1+rr)];n=len(X);delta=rr-static.reindex(X.date).to_numpy()
   out.append(dict(zip(keys,kk),period=period,policy=p,n=n,total=nav[-1]-1,annual=nav[-1]**(252/n)-1 if n>=252 else np.nan,dd=(nav/np.maximum.accumulate(nav)-1).min(),vol=np.std(rr,ddof=1)*np.sqrt(252),equity=X.equity.mean(),bond=X.bond.mean(),gold=X.gold.mean(),cash=(X.cash/X.nav).mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else np.nan,turn=X.turn.sum()/kk[2],fees=X.fees.sum()/kk[2]))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("capital==50000 and stress==False and policy in ['dynamic','dynamic_trend','static30','static30_trend','equity']").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(S.query("capital==50000 and stress==True and period=='new'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),orders=len(orders),common_days=len(common),basket_a=['510300','511010','518880'],basket_b=['510500','511260','159934'])),encoding='utf8')
