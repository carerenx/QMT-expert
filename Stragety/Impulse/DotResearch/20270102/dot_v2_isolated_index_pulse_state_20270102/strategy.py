"""Isolated size-index versus synchronized pulse, known-10am actual ETF replay."""
from pathlib import Path
from decimal import Decimal
import argparse,hashlib,importlib.util,json,math
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("v",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def freeze(cl,adj,bars,actions,quality):
 D=cl.index.tolist();codes=("510300","510500");raw=[];qadj=[];valid=[]
 for j in range(len(D)):
  ms=[];qs=[];vv=[]
  for c in codes:
   b=bars[c][j,5];a=adj[c].to_numpy();x=cl[c].to_numpy();cash,split,_=actions[c].get(D[j],(0.,1.,None));ref=(x[j-1]-cash)/split if j else np.nan
   good=bool(j>=10 and quality[c][j] and np.isfinite(b).all() and b[3]>0 and b[4]>0 and ref>0 and b[2]-.002<=b[5]/b[4]<=b[1]+.002)
   if not good:ms.append("unknown");qs.append(np.nan);vv.append(False);continue
   quote=a[j-1]*b[3]/ref;v=Decimal(str(quote));mode="dip" if v*25<Decimal(str(a[j-10]))*24 else "jump" if v*40>Decimal(str(a[j-3]))*41 else "none"
   ms.append(mode);qs.append(quote);vv.append(True)
  raw.append(ms);qadj.append(qs);valid.append(vv)
 rows=[];lock=-1
 for j in range(15,len(D)-18):
  if j<=lock or not all(valid[j]):continue
  a,b=raw[j];tr=[x in ("dip","jump") for x in (a,b)]
  if not any(tr):continue
  if all(tr) and a!=b:rows.append(dict(date=D[j],j=j,mode="contradictory",state="opposite",trigger="",hold=0,signal10=np.nan));continue
  mode=a if tr[0] else b;hold=12 if mode=="dip" else 3
  if all(tr):state="synchronized";trigger="510300";signal=qadj[j][0]
  else:
   k=0 if tr[0] else 1;other=1-k;prior=[x[other] for x in raw[j-5:j]]
   state=("isolated_large" if k==0 else "isolated_mid") if all(x=="none" for x in prior) else "recent_cross"
   trigger=codes[k];signal=qadj[j][k]
  rows.append(dict(date=D[j],j=j,mode=mode,state=state,trigger=trigger,hold=hold,signal10=signal));lock=j+hold+5
 return pd.DataFrame(rows),pd.DataFrame(dict(date=D,large=[x[0] for x in raw],mid=[x[1] for x in raw]))
def replay(e,code,cap,pressure,cl,adj,bars,actions,qual):
 D=cl.index.tolist();z=bars[code];ac=actions[code];q=qual[code];price=cl[code].to_numpy();cash=float(cap);qty=0;due={};bud=cap*(.5 if e.mode=="dip" else 1.);orders=[];daily=[];curve=[cash]
 flow=.005 if pressure else .01;impact=.0015 if pressure else .0005;fee=lambda g:max(5.,g*.0003)+g*impact
 ex=e.j+e.hold;confirm=False;maxerr=0.
 for j in range(e.j,min(ex+6,len(D))):
  day=D[j]
  if j>e.j and qty and day in ac:
   div,split,pay=ac[day]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=int(math.ceil(qty*split-1e-8))
  for p in list(due):
   if p<=day:cash+=due.pop(p)
  if j==e.j+3 and e.mode=="dip":
   confirm=adj[e.trigger].iloc[j-1]>e.signal10
   if confirm:bud=cash
  buy_allowed=j==e.j or (e.mode=="dip" and j==e.j+3 and confirm)
  before=cash;q0=qty;opening=qty;dayorders=[]
  for k in range(48):
   if 6<=k<=22 and q[j]:
    prev,bar=z[j,k-1:k+1]
    if np.isfinite(prev).all() and np.isfinite(bar).all() and min(prev[4],bar[4])>0 and bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002 and prev[2]-.002<=prev[5]/prev[4]<=prev[1]+.002:
     limit=int(min(prev[4],bar[4])*flow);side=0;n=0;p=0.
     if j>=ex and opening>0:
      side=-1;p=round(float(bar[2]),3);n=min(limit,opening);n=n if n==qty else n//100*100
     elif buy_allowed and j<ex and bud>0:
      side=1;p=round(float(bar[1]),3);n=min(limit//100*100,int(min(bud,cash)/(p*100))*100)
      while n>0 and n*p+fee(n*p)>min(cash,bud)+1e-8:n-=100
     if n>0:
      assert n<=limit and bar[2]-.002<=p<=bar[1]+.002 and (side>0 or n<=opening and j>e.j)
      g=n*p;f=fee(g);cash-=side*g+f;qty+=side*n
      if side>0:bud-=g+f
      else:opening-=n
      assert cash>=-1e-6 and qty>=0
      a=dict(date=e.date,code=code,capital=cap,pressure=pressure,day=day,bar_end=int(np.r_[575:691:5,785:901:5][k]),side=side,qty=n,price=p,fee=f,state=e.state,mode=e.mode);orders.append(a);dayorders.append(a)
   mark=z[j,k,3] if np.isfinite(z[j,k,3]) else price[j];curve.append(cash+sum(due.values())+qty*mark)
  c0=before+sum(-x["side"]*x["qty"]*x["price"]-x["fee"] for x in dayorders);n0=q0+sum(x["side"]*x["qty"] for x in dayorders);err=max(abs(c0-cash),abs(n0-qty));assert err<1e-6;maxerr=max(maxerr,err)
  nav=cash+sum(due.values())+qty*price[j];daily.append(dict(date=e.date,code=code,capital=cap,pressure=pressure,day=day,cash=cash,qty=qty,nav=nav,state=e.state,mode=e.mode))
  if j>=ex and not qty and not due:break
 settled=qty==0 and not due;v=np.array(curve)
 return dict(date=e.date,code=code,capital=cap,pressure=pressure,state=e.state,mode=e.mode,trigger=e.trigger,ret=nav/cap-1 if settled else np.nan,marked_ret=nav/cap-1,settled=settled,orders=len(orders),entered=any(z["side"]==1 for z in orders),dd=float((v/np.maximum.accumulate(v)-1).min()),confirm=confirm,ledger_error=maxerr),orders,daily
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;m=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,act,q,audit=m.load(r);D=cl.index.tolist();di={d:j for j,d in enumerate(D)}
 E,R=freeze(cl,adj,bars,act,q);E.to_csv(o/"frozen_events.csv",index=False);R.to_csv(o/"raw_states.csv",index=False);h=hashlib.sha256((o/"frozen_events.csv").read_bytes()).hexdigest()
 cut=800;cl2=cl.copy();adj2=adj.copy();cl2.iloc[cut:]*=1.1;adj2.iloc[cut:]*=1.1;E2,_=freeze(cl2,adj2,bars,act,q);pd.testing.assert_frame_equal(E[E.j<cut].reset_index(drop=True),E2[E2.j<cut].reset_index(drop=True))
 rows=[];orders=[];daily=[]
 for e in E[E.hold>0].itertuples():
  for code in ("510300","510500"):
   for cap in (20000,30000,50000):
    for press in (False,True):
     x,b,d=replay(e,code,cap,press,cl,adj,bars,act,q);rows.append(x);orders.extend(b);daily.extend(d)
 P=pd.DataFrame(rows);O=pd.DataFrame(orders);A=pd.DataFrame(daily);P.to_csv(o/"paths.csv",index=False);O.to_csv(o/"orders.csv",index=False);A.to_csv(o/"daily.csv",index=False);S=[]
 for key,g in P.groupby(["mode","state","code","capital","pressure"]):
  for pe,z in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
   x=z.ret.dropna().to_numpy();n=len(x)
   if not n:continue
   z=z[z.ret.notna()];bl=pd.DataFrame(dict(block=[di[d]//60 for d in z.date],r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);i=rng.integers(0,len(bl),(10000,len(bl)));b=bl[i].sum(1);b=b[:,0]/b[:,1]
   S.append(dict(mode=key[0],state=key[1],code=key[2],capital=key[3],pressure=key[4],period=pe,dates=n,mean=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975),mean_dd=z.dd.mean(),entered=int(z.entered.sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False)
 R=P.pivot(index=["date","mode","state","capital","pressure"],columns="code",values="ret").dropna().reset_index();R["mid_minus_large"]=R["510500"]-R["510300"];R.to_csv(o/"paired.csv",index=False)
 result=dict(events=len(E),traded_dates=int((E.hold>0).sum()),paths=len(P),settled=int(P.settled.sum()),fills=len(O),ledger_error=float(P.ledger_error.max()),prefix=True,freeze_sha=h);(o/"proof.json").write_text(json.dumps(result,indent=2));print(E.groupby(["mode","state"]).size().to_string());print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(5).to_string(index=False));print(result)
if __name__=="__main__":main()
