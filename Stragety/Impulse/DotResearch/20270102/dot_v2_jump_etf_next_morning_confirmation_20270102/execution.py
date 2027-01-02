"""Executable single-ETF pulse replay paired to frozen real stock accounts."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,math
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("etf",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def replay(e,code,cap,scenario,cost,cl,adj,bars,act,quality,entry_offset=0,enabled=True):
 D=cl.index.tolist();j0=D.index(e.date);price=cl[code].to_numpy();z=bars[code];ac=act[code];q=quality[code];t=cl["510300"].to_numpy();ta=adj["510300"].to_numpy();tr=act["510300"];tb=bars["510300"]
 cash=float(cap);qty=0;due={};bud=cap*(.5 if e.mode=="dip" else 1.);confirm=False;h=12 if e.mode=="dip" else 3;flow=.005 if scenario=="joint" else .01;delay=1 if scenario=="joint" else 0
 fee=lambda g,side:max(5.,g*.0003)+g*((.00152+(.0005 if side<0 else 0.)+(.001 if scenario=="joint" else 0.)) if cost=="stock_matched" else (.0015 if scenario=="joint" else .0005))
 def ref(j,c,a):
  div,split,_=a.get(D[j],(0.,1.,None));return (c[j-1]-div)/split
 sig=ta[j0-1]*tb[j0,5,3]/ref(j0,t,tr);assert quality["510300"][j0] and np.isfinite(sig)
 orders=[];daily=[];curve=[cash];maxerr=0.;firstqty=0
 def valid(bar):return bool(np.isfinite(bar).all() and bar[4]>0 and bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002)
 for j in range(j0,min(j0+h+6,len(D))):
  day=D[j];rel=j-j0
  if rel>0 and qty and day in ac:
   div,split,pay=ac[day]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for x in list(due):
   if x<=day:cash+=due.pop(x)
  if rel==3 and e.mode=="dip":
   confirm=ta[j-1]>sig+1e-12
   if confirm:
    # Match stock kernel: 10am marks determine equal target less existing exposure.
    mark=z[j,5,3] if q[j] and np.isfinite(z[j,5,3]) else price[j-1]
    nav=cash+qty*mark;bud=min(cash,max(0.,nav-qty*mark))
  before=cash;opening=qty;qa=qty;dayorders=[];rf=ref(j,price,ac)
  for k in range(48):
   if 6+delay<=k<=22 and q[j] and valid(z[j,k-1]) and valid(z[j,k]):
    prev,bar=z[j,k-1:k+1];maxq=int(min(prev[4],bar[4])*flow);side=1 if rel<h else -1;n=0;p=0.
    if side>0 and bud>0 and rel>=entry_offset and enabled:
     limit=math.floor(min(prev[3]*1.01,rf*1.095)*1000+1e-8)/1000;p=round(float(bar[1]),3)
     if p<=limit+1e-8 and p>=bar[2]-.0011:
      n=min(maxq//100*100,int(min(bud,cash)/(100*p))*100)
      while n>0 and n*p+fee(n*p,side)>min(cash,bud)+1e-8:n-=100
    elif side<0 and opening>0:
     limit=math.ceil(max(prev[3]*.99,rf*.905)*1000-1e-8)/1000;p=round(float(bar[2]),3)
     if p>=limit-1e-8 and p<=bar[1]+.0011:n=int(qty) if qty<=maxq and qty==opening else min(opening//100*100,maxq//100*100)
    if n>0:
     assert n<=maxq and (n%100==0 or side<0 and n==qty) and bar[2]-.0011<=p<=bar[1]+.0011 and (side>0 or n<=opening)
     g=n*p;f=fee(g,side);cash-=side*g+f;qty+=side*n
     if side>0:bud-=g+f
     else:opening-=n
     assert cash>=-1e-6 and qty>=0
     x=dict(date=e.date,group=e.group,mode=e.mode,code=code,capital=cap,scenario=scenario,cost=cost,day=day,bar_end=int(np.r_[575:691:5,785:901:5][k]),side=side,qty=n,price=p,fee=f,limit=limit,cash_after=cash);orders.append(x);dayorders.append(x)
   mark=z[j,k,3] if np.isfinite(z[j,k,3]) else price[j];curve.append(cash+sum(due.values())+qty*mark)
  cc=before+sum(-x["side"]*x["qty"]*x["price"]-x["fee"] for x in dayorders);rr=qa+sum(x["side"]*x["qty"] for x in dayorders);err=max(abs(cc-cash),abs(rr-qty));assert err<1e-6;maxerr=max(maxerr,err)
  nav=cash+sum(due.values())+qty*price[j];assert nav>0;daily.append(dict(day=day,nav=nav,qty=qty,cash=cash,exposure=qty*price[j]/nav))
  if rel==0:firstqty=qty
  if rel>=h and qty==0 and not due:break
 settled=qty==0 and not due;V=np.asarray(curve);ret=nav/cap-1 if settled else np.nan
 return dict(date=e.date,group=e.group,mode=e.mode,code=code,capital=cap,scenario=scenario,cost=cost,ret=ret,settled=settled,dd=float((V/np.maximum.accumulate(V)-1).min()),confirm=confirm,exposure_days=sum(x["exposure"] for x in daily),fees=sum(x["fee"] for x in orders),orders=len(orders),first_qty=firstqty,max_error=maxerr),orders
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 F=pd.read_csv(o/"states.csv");Q=F.pivot(index="date",columns="omit",values="state");T=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");T=T[T.group==T.state_pool].copy();T["state"]=T.prior.map(Q[-1]);assert T.state.isin(["high","low"]).all() and (T.prior<T.date).all();T["stable"]=[sum(Q.loc[x,i]==Q.loc[x,-1] for i in range(5)) for x in T.prior];T[["date","prior","mode","group","state","stable"]].to_csv(o/"frozen_events.csv",index=False)
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,act,quality,audit=m.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 # Stock outcomes are opened after event freeze. Source baseline verified by Study412.
 R=pd.read_csv(r/"dot_v2_sync_pulse_holding_horizon_20270102"/"results.csv");R=R[R.fresh&R.settled&(R.horizon_policy=="baseline")&(R.group==R.state_pool)&R.capital.isin([30000,50000])].copy();R=R.merge(T[["date","group","state","stable"]],on=["date","group"],validate="many_to_one")
 E=[];O=[]
 for e in R[["date","group","mode","capital","scenario"]].drop_duplicates().itertuples():
  code="510300" if e.group=="hs300" else "510500"
  for cost in ("ETF","stock_matched"):
   x,b=replay(e,code,e.capital,e.scenario,cost,cl,adj,bars,act,quality);E.append(x);O.extend(b)
 A=pd.DataFrame(E);O=pd.DataFrame(O);A.to_csv(o/"etf_paths.csv",index=False);O.to_csv(o/"etf_orders.csv",index=False)
 P=R.merge(A,on=["date","group","mode","capital","scenario"],suffixes=("_stock","_etf"),validate="many_to_many");P["confirm_match"]=P.confirmed==P.confirm
 P["stock"]=P.ret_stock;P["etf"]=P.ret_etf;P["mapped"]=np.where(P.state=="high",P.stock,P.etf);P["inverse"]=np.where(P.state=="high",P.etf,P.stock);P["stock_scaled"]=P.stock*np.minimum(1.,P.exposure_days_etf/np.maximum(P.exposure_days_stock,1e-12));P["etf_scaled"]=P.etf*np.minimum(1.,P.exposure_days_stock/np.maximum(P.exposure_days_etf,1e-12));P["mapped_scaled"]=np.where(P.state=="high",P.stock_scaled,P.etf_scaled)
 P.to_csv(o/"paired.csv",index=False);V=P[P.settled_etf&P.confirm_match].copy();S=[]
 K=["mode","gate","capital","scenario","cost"]
 for k,w in V.groupby(K):
  for period,g in [("all",w),("2024+",w[w.date>="2024-01-01"])]:
   for state,v in [("all",g),("high",g[g.state=="high"]),("low",g[g.state=="low"])]:
    for control in ("stock","etf","inverse"):
     x=(v.mapped-v[control]).to_numpy();n=len(x)
     if not n:continue
     bl=pd.DataFrame(dict(block=[di[d]//60 for d in v.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
     S.append(dict(**dict(zip(K,k)),period=period,state=state,control=control,dates=n,stock=v.stock.mean(),etf=v.etf.mean(),mapped=v.mapped.mean(),base=v[control].mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),exposure_days_delta=(v.exposure_days_stock-v.exposure_days_etf).mean(),scaled_diff=(v.stock_scaled-v.etf_scaled).mean(),fees_delta=(v.fee_total-v.fees).mean(),stable=int((v.stable==5).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(etf_paths=len(A),settled=int(A.settled.sum()),fills=len(O),stock_gate_pairs=len(P),valid_pairs=len(V),confirm_mismatch=int((~P.confirm_match).sum()),cash_error=float(A.max_error.max()),event_sha=sha(o/"frozen_events.csv"),state_sha=sha(o/"states.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period=="all")&(S.state=="all")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


