"""Study366: actionable intraday gap dislocation/early repair. Research only."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("verified",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def signals(dates,rawclose,bars,actions):
    ref=np.empty(len(dates));ref[0]=rawclose[0]
    for i in range(1,len(dates)):
        cash,split,_=actions.get(dates[i],(0.,1.,""))
        ref[i]=(rawclose[i-1]-cash)/split
    gap=np.log(bars[:,0,0]/ref);gap[0]=np.nan
    g=pd.Series(gap,index=dates)
    sigma=g.rolling(20).std().shift(1)
    center=g.rolling(20).mean().shift(1)
    score=(g-center)/sigma
    rebound=bars[:,0,3]>bars[:,0,0]
    # Require 5m open and completed close positive volume; all quality guards
    # handled separately by simulator, not signal selection.
    good=np.isfinite(score.to_numpy())&(bars[:,0,4]>0)&(ref>0)
    out=pd.DataFrame(dict(gap=g,score=score,rebound=rebound,qualified=good&(score.to_numpy()<=-2)),index=dates)
    return out

def calendar(signal):
    e=[];lock=-1
    for i,x in enumerate(signal.itertuples()):
        if i>lock and x.qualified:
            lock=i+5
            e.append(dict(date=x.Index,i=i,state="early_repair" if x.rebound else "unrepaired",gap=x.gap,score=x.score))
    return pd.DataFrame(e)

def simulate(close,bars,actions,quality,signal,ev,code,scope,capital,pressure,module):
    dates=close.index.tolist();prices=close[code].to_numpy();z=bars[code];ac=actions[code];ok=quality[code]
    event={int(x.i):x for x in ev.itertuples()}
    cash=float(capital);qty=0;due={};expiry=-1;orders=[];rows=[];last=capital;decision=""
    impact=.0015 if pressure else .0005;flow=.005 if pressure else .01
    for i in range(21,len(dates)):
        dt=dates[i]
        if qty and dt in ac:
            div,split,pay=ac[dt]
            if div:due[pay]=due.get(pay,0.)+qty*div
            if split!=1:qty=int(np.ceil(qty*split-1e-8))
        for pay in list(due):
            if pay<=dt:cash+=due.pop(pay)
        # Early repair signal only after 09:35 bar. Hold two sessions until
        # i+2, always sell before any subsequent event (lock 5 sessions).
        if i in event and qty==0 and scope in ("all",event[i].state):
            expiry=i+2;decision=dt
        # Entry day only, never buy a later delayed exposure.
        want=i in event and decision==dt
        opening_qty=qty
        for k in range(1,8):
            if not ok[i]:break
            prev,bar=z[i,k-1:k+1]
            if min(prev[4],bar[4])<=0 or not bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002:continue
            capacity=int(min(prev[4],bar[4])*flow)
            if qty>0 and i>=expiry:
                side=-1;n=min(qty,opening_qty,capacity)
                if n<qty:n=n//100*100
                price=round(float(bar[2]),3)
            elif want:
                side=1;price=round(float(bar[1]),3);n=min(int(cash/(price*100))*100,capacity//100*100)
                while n>0 and n*price+module.fees(n*price,impact)>cash:n-=100
            else:break
            if not n:continue
            fee=module.fees(n*price,impact)
            if side<0:opening_qty-=n
            qty+=side*n;cash-=side*n*price+fee
            assert cash>=-1e-6 and qty>=0 and (side>0 or dt>decision)
            orders.append(dict(date=dt,signal_date=decision,signal_minute=575,entry_exit_minute=int(module.GRID[k]),side=side,qty=n,price=price,fee=fee))
        nav=cash+sum(due.values())+qty*prices[i]
        assert nav>0
        rows.append(dict(date=dt,qty=qty,cash=cash,nav=nav,ret=nav/last-1));last=nav
    return pd.DataFrame(rows),pd.DataFrame(orders)
def self_test():
    rng=np.random.default_rng(42);n=250;d=pd.date_range("2020-01-01",periods=n).strftime("%Y-%m-%d").tolist()
    cl=np.exp(np.cumsum(rng.normal(0,.01,n)));z=np.ones((n,48,6));z[:,0,0]=cl*(1+rng.normal(0,.01,n));z[:,0,3]=z[:,0,0]*(1+rng.normal(0,.002,n));z[:,0,4]=1e5
    a=signals(d,cl,z,{})
    pd.testing.assert_frame_equal(a.iloc[:150],signals(d[:150],cl[:150],z[:150],{}))
    # Mutate today's later bars/final close; same-day signal must not change.
    zz=z.copy();cc=cl.copy();zz[150,1:]*=1.5;cc[150]*=1.5
    pd.testing.assert_series_equal(a.iloc[150],signals(d,cc,zz,{}).iloc[150])
    print("SELF_TEST passed",flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
 a.out.mkdir(parents=True,exist_ok=True);self_test();m=mod(a.loader);close,adj,mats,actions,quality,audit=m.load(a.root)
 daily=[];orders=[];events=[];rows=[];returns=[]
 for code in ("510300","510500"):
    sig=signals(close.index.tolist(),close[code].to_numpy(),mats[code],actions[code]);ev=calendar(sig);e=ev.copy();e["code"]=code;events.append(e)
    for scope in ("all","early_repair","unrepaired"):
     for cap in (20000,30000,50000):
      for pressure in (False,True):
       r,o=simulate(close,mats,actions,quality,sig,ev,code,scope,cap,pressure,m)
       key=dict(code=code,scope=scope,capital=cap,pressure=pressure)
       for k,v in key.items():r[k]=v;o[k]=v
       daily.append(r);orders.append(o)
       for pe,v in [("all",r),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
        if len(v):rows.append(dict(**key,period=pe,**m.stats(v)))
       for j,x in ev.iterrows():
        nd=ev.date.iloc[j+1] if j+1<len(ev) else "9999-99-99";g=r[(r.date>=x.date)&(r.date<nd)]
        if len(g):returns.append(dict(**key,date=x.date,state=x.state,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 P=pd.concat(daily);O=pd.concat(orders);E=pd.DataFrame(returns)
 assert (P.cash>=-1e-6).all() and (O[O.side==1].qty%100==0).all()
 assert (O[O.side==1].signal_minute<O[O.side==1].entry_exit_minute).all() and (O[O.side==-1].date>O[O.side==-1].signal_date).all()
 P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.concat(events).to_csv(a.out/"events.csv",index=False);pd.DataFrame(rows).to_csv(a.out/"summary.csv",index=False)
 T=[]
 for k,g in E[(E.scope=="all")&E.flat].groupby(["code","capital","pressure","state"]):
  for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
   if not len(v):continue
   z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];bs=z[ix].mean(1)
   T.append(dict(code=k[0],capital=k[1],pressure=k[2],state=k[3],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(bs,.025),hi=np.quantile(bs,.975)))
 T=pd.DataFrame(T);T.to_csv(a.out/"event_summary.csv",index=False);print(T[(T.capital==50000)&T.pressure].round(4).to_string(index=False));print("accounts",len(daily),"rows",len(P),"orders",len(O),"events",len(E),"not flat",int((~E.flat).sum()))
if __name__=="__main__":main()

