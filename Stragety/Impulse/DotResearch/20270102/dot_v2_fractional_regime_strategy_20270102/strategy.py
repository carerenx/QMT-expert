"""Offline slow, fractional exposure regime policy. Run as a script with --root and --out.
Uses study357 strategy.py for immutable verified input loader; no brokerage connection."""
import argparse, importlib.util, math, sys
from pathlib import Path
import numpy as np
import pandas as pd

def load_module(path):
    spec=importlib.util.spec_from_file_location("study357",path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def weights(adj):
    # One ETF 510300; continuous exposure rather than selecting recent winner.
    r=np.log(adj["510300"]).diff()
    vol=r.rolling(20).std()*np.sqrt(252)
    target=(.10/vol).clip(upper=1)
    trend=np.log(adj["510300"]).diff(60)
    median=vol.rolling(252).median().shift(1)
    high=vol>median
    # State multipliers fixed before result; 25% residual exposure in bear,
    # 50% in high-vol positive trend, full risk budget in quiet positive trend.
    multiplier=np.select([trend.gt(0)&~high,trend.gt(0)&high,trend.le(0)&~high],[1,.5,.5],default=.25)
    out=pd.DataFrame(dict(target=target,regime=target*multiplier,
                          trend=np.where(trend>0,target,0.),
                          static50=.5,static25=.25,passive=1.,
                          valid=median.notna()&trend.notna()))
    return out

def run(close,adj,bars,actions,quality,module,capital,pressure,policy,clock,offset,band=.10):
    c="510300";days=close.index.tolist();prices=close[c].to_numpy();bars=bars[c]
    ac=actions[c];ok=quality[c];w=weights(adj)
    start=int(np.flatnonzero(w.valid.to_numpy())[0])+1
    holdings=0;cash=float(capital);receivable={};daily=[];orders=[];previous=capital;desired=None;decision_date=None
    flow=.005 if pressure else .01;impact=.0015 if pressure else .0005
    for i in range(start,len(days)):
        date=days[i]
        if date in ac and holdings:
            dividend,split,pay=ac[date]
            if dividend:receivable[pay]=receivable.get(pay,0.)+holdings*dividend
            if split!=1:holdings=math.ceil(holdings*split-1e-8)
        for pay in list(receivable):
            if pay<=date:cash+=receivable.pop(pay)
        if i>=start+offset and (i-start-offset)%clock==0:
            desired=float(w.iloc[i-1][policy]);decision_date=days[i-1]
        # Desired exposure calculated prior day. Current first complete 5m quote
        # determines sizing at 09:35; execution begins in later bar 09:40.
        qty0=holdings
        if desired is not None and ok[i] and bars[i,0,4]>0:
            first=float(bars[i,0,3]);nav=cash+sum(receivable.values())+holdings*first
            actual=holdings*first/nav
            if abs(actual-desired)>band or (holdings==0 and desired>0) or (desired==0 and holdings):
                target=int(math.floor(nav*desired/first/100))*100
                delta=target-holdings
                for k in range(1,8):
                    if delta==0:break
                    old,bar=bars[i,k-1:k+1]
                    if min(old[4],bar[4])<=0 or not bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002:continue
                    cap=int(min(old[4],bar[4])*flow)
                    side=1 if delta>0 else -1
                    price=round(float(bar[1] if side>0 else bar[2]),3)
                    # Target changes fixed only by scheduled signal, implementation may
                    # retry in the following session using then-known price; the fixed target is also rebalanced when the 10% drift band is breached.
                    n=min(abs(delta),cap)//100*100
                    if side<0 and target==0 and holdings<=cap:n=holdings
                    if side>0:
                        while n>0 and n*price+module.fees(n*price,impact)>cash:n-=100
                    if n<=0:continue
                    if side<0:assert n<=qty0;qty0-=n
                    fee=module.fees(n*price,impact)
                    cash-=side*n*price+fee;holdings+=side*n;delta-=side*n
                    assert cash>=-1e-6 and holdings>=0
                    orders.append(dict(date=date,signal_date=decision_date,qty=n,side=side,price=price,fee=fee,cash_after=cash,holdings_after=holdings,minute=int(module.GRID[k])))
        nav=cash+sum(receivable.values())+holdings*prices[i]
        assert nav>0
        daily.append(dict(date=date,ret=nav/previous-1,nav=nav,cash=cash,holdings=holdings,receivable=sum(receivable.values()),exposure=holdings*prices[i]/nav,desired=desired,signal_date=decision_date))
        previous=nav
    return pd.DataFrame(daily),pd.DataFrame(orders)

def self_test():
    rng=np.random.default_rng(20270102)
    d=pd.DataFrame({"510300":np.exp(np.cumsum(rng.normal(0,.02,500)))})
    a=weights(d);pd.testing.assert_frame_equal(a.iloc[:400],weights(d.iloc[:400]))
    b=d.copy();b.iloc[400:]*=100;pd.testing.assert_frame_equal(a.iloc[:400],weights(b).iloc[:400])
    assert a.loc[a.valid,"regime"].between(0,1).all()
    print("SELF_TEST passed",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);self_test();m=load_module(a.loader)
    close,adj,bars,actions,quality,audit=m.load(a.root)
    policies=["regime","target","trend","static50","static25","passive"]
    W=weights(adj);W.to_csv(a.out/"weights.csv")
    rows=[];orders=[];summ=[];paired=[]
    for capital in (20000,30000,50000):
      for pressure in (False,True):
       for offset in (0,10):
        paths={}
        for policy in policies:
            r,o=run(close,adj,bars,actions,quality,m,capital,pressure,policy,20,offset)
            key=dict(capital=capital,pressure=pressure,offset=offset,policy=policy)
            for k,v in key.items():r[k]=v;o[k]=v
            rows.append(r);orders.append(o);paths[policy]=r.set_index("date").ret
            for pe,v in [("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
                if len(v):summ.append(dict(**key,period=pe,**m.stats(v),mean_exposure=float(v.exposure.mean())))
        for ctrl in ("target","static50","static25"):
            z=np.log1p(paths["regime"])-np.log1p(paths[ctrl])
            for pe,v in [("all",z),("2024+",z[z.index>="2024-01-01"]),("late2026",z[z.index>="2026-08-07"])]:
                q=v.groupby(v.index.str[:7]).sum().to_numpy();n=len(q)
                rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,math.ceil(n/3)))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];s=q[ix].sum(1)
                paired.append(dict(capital=capital,pressure=pressure,offset=offset,control=ctrl,period=pe,months=n,log_alpha=q.sum(),trim_best3=np.sort(q)[:-3].sum(),lo=np.quantile(s,.025),hi=np.quantile(s,.975)))
    pd.concat(rows).to_csv(a.out/"daily.csv",index=False);pd.concat(orders).to_csv(a.out/"orders.csv",index=False)
    s=pd.DataFrame(summ);s.to_csv(a.out/"summary.csv",index=False);pd.DataFrame(paired).to_csv(a.out/"paired.csv",index=False)
    print(s[(s.capital==50000)&s.pressure].round(4).to_string(index=False))
if __name__=="__main__":main()


