"""Study552: actual 3-session ETF expiry-state risk-budget event strategy, offline."""
from pathlib import Path
import argparse,importlib.util,math,json,hashlib
import numpy as np,pandas as pd
PRODUCT={"IO":"510300","HO":"510050","MO":"159845"}
P=("state","standard","inverse","all_adjusted","static75","full","matched_weight")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def weight(vol,high,p,matched):
 v=vol
 if p=="state" and high:v*=.8
 elif p=="inverse" and not high:v*=.8
 elif p=="all_adjusted":v*=.8
 if p=="static75":return .75
 if p=="full":return 1.
 if p=="matched_weight":return matched
 return float(np.clip(.20/v,.25,1.))
def simulate(src,C,B,Q,ac,j,cap,stress,w):
 dt=C.index;px=C.to_numpy(float);cash=float(cap);qty=0;due={};target=None;initial_qty=0;orders=[];marks=[];entry=j+1;exit=j+3;end=min(exit+2,len(C)-1);settled=False
 for i in range(entry,end+1):
  day=dt[i]
  if day in ac and qty:
   div,split,pay=ac[day]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=day:cash+=due.pop(pay)
  before_cash=cash;before_qty=qty;daily=[]
  if i==entry and Q[i] and src.good(B[i,0]):
   mark=B[i,0,3];target=math.floor(cap*w/(mark*100))*100
   for k in range(1,8):
    a,b=B[i,k-1],B[i,k]
    if not (src.good(a) and src.good(b)):continue
    price=round(float(b[1]),3);capacity=int(min(a[4],b[4])*.005);n=min(target-qty,capacity//100*100,int(cash/(price*100))*100)
    n=n//100*100
    while n>0 and n*price+src.fee(n,price,stress)>cash+1e-8:n-=100
    if n<=0:continue
    fee=src.fee(n,price,stress);qty+=n;cash-=n*price+fee
    z=dict(date=day,bar=k,side=1,qty=n,price=price,fee=fee,capacity=capacity);daily.append(z);orders.append(z)
    if qty>=target:break
   initial_qty=qty
  if i>=exit and qty and Q[i]:
   # Fixed predetermined closing window on third day; failed exit retry morning next two sessions.
   bars=range(41,48) if i==exit else range(1,8);sellable=qty
   for k in bars:
    a,b=B[i,k-1],B[i,k]
    if not (src.good(a) and src.good(b)):continue
    price=round(float(b[2]),3);capacity=int(min(a[4],b[4])*.005);n=min(qty,capacity,sellable)
    if n!=qty:n=n//100*100
    if n<=0:continue
    fee=src.fee(n,price,stress);qty-=n;cash+=n*price-fee;sellable-=n
    z=dict(date=day,bar=k,side=-1,qty=n,price=price,fee=fee,capacity=capacity);daily.append(z);orders.append(z)
    if qty==0:break
  cc=before_cash;qq=before_qty
  for z in daily:cc-=z["side"]*z["qty"]*z["price"]+z["fee"];qq+=z["side"]*z["qty"];assert z["qty"]<=z["capacity"]
  assert abs(cc-cash)<1e-6 and qq==qty and cash>=-1e-6 and qty>=0
  nav=cash+sum(due.values())+qty*px[i];marks.append(nav)
  if i>=exit and qty==0:settled=True;break
 ret=marks[-1]/cap-1;rs=np.diff(np.r_[cap,marks])/np.r_[cap,marks][:-1]
 return dict(net=ret,filled=initial_qty>0,settled=settled,qty_remaining=qty,entry_qty=initial_qty,exit_date=dt[i],risk=float(np.sqrt(np.mean(rs**2)*244)),fees=sum(z["fee"] for z in orders)/cap,turnover=sum(z["qty"]*z["price"] for z in orders)/cap,maxdd=float(np.min(np.array([cap]+marks)/np.maximum.accumulate([cap]+marks)-1))),orders
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=module(r/"dot_v2_option_blend_risk_target_actual_20270102"/"strategy.py");sources=src.actual_sources(r,o)
 q=r/"dot_v2_expiry_oi_concentration_state_20270102"/"events_local.csv";E=pd.read_csv(q);R=[];O=[]
 for prod,g in E.groupby("product"):
  C,adj,B,ac,Q=sources[prod];matched=np.mean([weight(x.prior_ewma,x.high,"state",0.) for x in g.itertuples()])
  for x in g.itertuples():
   if x.date not in C.index or C.index.get_loc(x.date)+3>=len(C):continue
   j=C.index.get_loc(x.date)
   for cap in (30000,50000):
    for stress in (.0015,.003):
     for pol in P:
      w=weight(x.prior_ewma,x.high,pol,matched);v,orders=simulate(src,C,B,Q,ac,j,cap,stress,w)
      k=dict(product=prod,signal_date=x.date,high=x.high,capital=cap,stress=stress,policy=pol,weight=w)
      R.append(dict(**k,**v))
      for z in orders:O.append(dict(**k,**z))
 R=pd.DataFrame(R);O=pd.DataFrame(O)
 # No fill/settlement omissions: use only common settled events for paired comparisons, report all failed events.
 keys=["product","signal_date","capital","stress"];common=R.groupby(keys).settled.all().rename("common_settled").reset_index();R=R.merge(common,on=keys,validate="many_to_one")
 T=R[R.common_settled].groupby(["product","capital","stress","policy","high"]).agg(events=("net","size"),mean_net=("net","mean"),median_net=("net","median"),mean_risk=("risk","mean"),mean_fees=("fees","mean"),mean_target=("weight","mean"),filled=("filled","sum"),mean_maxdd=("maxdd","mean")).reset_index()
 K=[]
 for k,g in R[R.common_settled].groupby(["product","capital","stress"]):
  a0=g[g.policy=="state"].set_index("signal_date")
  for pol in P[1:]:
   b0=g[g.policy==pol].set_index("signal_date");assert a0.index.equals(b0.index)
   v=(a0.net-b0.net).to_numpy();q0=(a0.risk-b0.risk).to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=rng.integers(0,n,(10000,n));z=v[ix].mean(1)
   K.append(dict(product=k[0],capital=k[1],stress=k[2],control=pol,events=n,mean_net_delta=v.mean(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),trim=np.sort(v)[:-min(3,n-1)].mean(),mean_risk_delta=q0.mean(),positive=int((v>0).sum())))
 K=pd.DataFrame(K);R.to_csv(o/"events.csv",index=False);O.to_csv(o/"orders.csv",index=False);T.to_csv(o/"summary.csv",index=False);K.to_csv(o/"paired.csv",index=False)
 proof=dict(source_events=len(E),accounts=len(R),fills=len(O),unsettled=int((~R.settled).sum()),unfilled=int((~R.filled).sum()),common_settled=int(R.common_settled.sum()),source_sha=hashlib.sha256(q.read_bytes()).hexdigest(),actual_5min=True,oracle_not_executable=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(K[(K.capital==50000)&(K.stress==.0015)].round(5).to_string(index=False))
if __name__=="__main__":main()
