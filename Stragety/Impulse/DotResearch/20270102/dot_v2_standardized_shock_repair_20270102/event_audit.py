"""Study 359 event-level reconciliation from study output; no market data modification."""
from pathlib import Path
import argparse
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args().out
 d=pd.read_csv(a/"daily.csv");o=pd.read_csv(a/"orders.csv");e=pd.read_csv(a/"events.csv",keep_default_na=False)
 assert (d.cash>=-1e-6).all() and (o.signal_date<o.date).all()
 assert (o[o.side==1].qty%100==0).all()
 rows=[]
 # Continuous accounts reconciled by the common causal event calendar.
 for (sc,po,cap,stress),g in d.groupby(["scope","policy","capital","pressure"]):
  ev=e[(e.scope==sc)&(e.policy==po)].sort_values("date").reset_index(drop=True)
  for i,x in ev.iterrows():
   next_date=ev.date.iloc[i+1] if i+1<len(ev) else "9999-99-99"
   v=g[(g.date>x.date)&(g.date<=next_date)]
   # Event interval includes all delayed exits before the next entry.
   # Next shock close is still before next executable entry.
   if not len(v):continue
   rows.append(dict(scope=sc,policy=po,capital=cap,pressure=stress,event=x.event,date=x.date,trend=x.trend,entered=bool(x.entry_signal),ret=float(np.prod(1+v.ret)-1),flat_end=bool(v.iloc[-1].qty==0)))
 E=pd.DataFrame(rows);E.to_csv(a/"event_returns.csv",index=False)
 assert E.flat_end.all(),E[~E.flat_end].head()
 S=[]
 for k,x in E[E.scope=="all"].groupby(["capital","pressure","policy","trend"]):
  for pe,y in [("all",x),("2024+",x[x.date>="2024-01-01"]),("late2026",x[x.date>="2026-08-07"])]:
   if not len(y):continue
   z=np.log1p(y.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102)
   ix=((rng.integers(0,n,size=(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n]
   b=z[ix].sum(1)/n
   S.append(dict(capital=k[0],pressure=k[1],policy=k[2],trend=k[3],period=pe,n=n,mean=float(y.ret.mean()),positive=float((y.ret>0).mean()),trim_best3=float(np.sort(z)[:-3].mean()) if n>3 else np.nan,lo=float(np.quantile(b,.025)),hi=float(np.quantile(b,.975))))
 S=pd.DataFrame(S);S.to_csv(a/"event_summary.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(4).to_string(index=False))
 print("Verified account days",len(d),"orders",len(o),"event intervals",len(E),"all flat",E.flat_end.all(),flush=True)
if __name__=="__main__":main()

