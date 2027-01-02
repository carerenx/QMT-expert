
"""Study 451: prequential round-trip-cost gate on the frozen global volatility
curve strategy; preserve active schedule while avoiding unsupported switches."""
import argparse,hashlib,json,math,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
CODES=("510300","510500")
POLICIES=("plain","cost","cost_mean","persist","retain","same300","same500","passive300","passive500")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def friction(bars,q,i):
 result={}
 for code in CODES:
  x=bars[code][max(0,i-19):i+1];valid=q[code][max(0,i-19):i+1];x=x[valid]
  if len(x)<10:
   result["buy"+code[-3:]]=np.nan;result["sell"+code[-3:]]=np.nan;continue
  lo=x[:,1:8,2];hi=x[:,1:8,1];prev=x[:,:7,3];ok=(x[:,1:8,4]>0)&(x[:,:7,4]>0)&(prev>0)
  result["buy"+code[-3:]]=float(np.quantile(np.maximum(hi[ok]/prev[ok]-1,0),.75))
  result["sell"+code[-3:]]=float(np.quantile(np.maximum(1-lo[ok]/prev[ok],0),.75))
 return result
def prequential(adj,W,bars,q):
 first=int(np.flatnonzero(W.valid)[0]);s=W.state;target=W.state_target;rows=[];hist=[]
 D=adj.index.tolist();R=np.log(adj[list(CODES)])
 for i in range(first,len(D)-1,10):
  # Previous nonoverlapping scheduled window matures at current close or earlier.
  if hist:
   j=hist[-1]["i"];assert i-j==10
   if hist[-1]["target"]:
    c=hist[-1]["target"];other=CODES[1] if c==CODES[0] else CODES[0]
    hist[-1]["payoff"]=float((R.iloc[i][c]-R.iloc[j][c])-(R.iloc[i][other]-R.iloc[j][other]))
    hist[-1]["maturity"]=D[i]
  h=[x for x in hist if x["state"]==s.iloc[i] and "payoff" in x][-24:]
  assert all(x["maturity"]<=D[i] for x in h)
  v=np.array([x["payoff"] for x in h]);mean=float(v.mean()) if len(v) else np.nan
  lower=mean-float(v.std(ddof=1))/np.sqrt(len(v)) if len(v)>=2 else np.nan
  rows.append(dict(signal_date=D[i],state=s.iloc[i],proposed=target.iloc[i],n=len(v),mean=mean,lower=lower,latest_maturity=max((x["maturity"] for x in h),default=""),**friction(bars,q,i)))
  hist.append(dict(i=i,state=s.iloc[i],target=target.iloc[i]))
 return pd.DataFrame(rows).set_index("signal_date")

def execute_gate(close,sig,mats,actions,quality,capital,pressure,gate,pre,step=10):
 """Exact previous decision date carried for late fills; ask no brokerage."""
 flow=.005 if pressure else .01;impact=.0015 if pressure else .0005
 dates=close.index.tolist();start=int(np.flatnonzero(sig.valid.to_numpy())[0])+1
 cash=float(capital);qty=0;pos="";target="";due={};rows=[];orders=[];last=capital;signal_date="";state="";maxerr=0.;previous_desired="";decisions=[]
 fee=lambda g:max(5.,g*.0003)+g*impact
 for i in range(start,len(dates)):
  dt=dates[i];s=sig.iloc[i-1]
  if pos and dt in actions[pos]:
   div,split,pay=actions[pos][dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  if (i-start)%step==0:
   proposed=s.state_target;signal_date=dates[i-1];state=s.state;target=proposed;record=pre.loc[signal_date];reason="mandatory_or_unchanged";cost=np.nan;lo=record.lower;mean=record["mean"];n=int(record.n)
   if proposed and pos and proposed!=pos:
    if gate=="retain":target=pos;reason="hold_until_cash"
    elif gate=="persist":
     if proposed!=previous_desired:target=pos;reason="wait_second_signal"
     else:reason="second_signal"
    elif gate in ("cost","cost_mean"):
     k1="sell"+pos[-3:];k2="buy"+proposed[-3:]
     cost=2*(max(5.,last*.0003)/last+impact)+record[k1]+record[k2]
     estimate=lo if gate=="cost" else mean
     if n<8 or not np.isfinite(cost) or not np.isfinite(estimate) or estimate<=cost:target=pos;reason="insufficient_mature_advantage"
     else:reason="qualified_cost_threshold"
    else:reason="plain_switch"
   previous_desired=proposed
   decisions.append(dict(date=dt,signal_date=signal_date,state=state,proposed=proposed,prior_pos=pos,target=target,reason=reason,n=n,mean=mean,lower=lo,cost=cost,nav=last))
  before_cash=cash;before_qty=qty;opening_pos=pos;opening_qty=qty;buy_started=False;today=[]
  for k in range(1,8):
   if pos and pos!=target:c=pos;side=-1
   elif target and (not pos or (pos==target and buy_started)):c=target;side=1
   else:break
   if not quality[c][i]:continue
   prev,bar=mats[c][i,k-1:k+1]
   if min(prev[4],bar[4])<=0 or not bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002:continue
   capacity=int(min(prev[4],bar[4])*flow)
   if side<0:
    assert pos==opening_pos;n=min(qty,opening_qty,capacity)
    if n<qty:n=n//100*100
    px=round(float(bar[2]),3)
   else:
    px=round(float(bar[1]),3);n=min(int(cash/(px*100))*100,capacity//100*100)
    while n>0 and n*px+fee(n*px)>cash+1e-8:n-=100
   if n<=0:continue
   f=fee(n*px)
   if side<0:
    qty-=n;opening_qty-=n;cash+=n*px-f
    if qty==0:pos=""
   else:qty+=n;pos=c;cash-=n*px+f;buy_started=True
   x=dict(date=dt,signal_date=signal_date,state=state,code=c,side=side,qty=n,price=px,fee=f,cash=cash,minute=int(GRID[k]),capacity=capacity)
   orders.append(x);today.append(x);assert cash>=-1e-6 and qty>=0 and n<=capacity and signal_date<dt
  err=max(abs(before_cash+sum(-x["side"]*x["qty"]*x["price"]-x["fee"] for x in today)-cash),abs(before_qty+sum(x["side"]*x["qty"] for x in today)-qty));assert err<1e-6;maxerr=max(maxerr,err)
  nav=cash+sum(due.values())+(float(close.iloc[i][pos])*qty if pos else 0.);assert nav>0 and ((not pos)==(qty==0))
  rows.append(dict(date=dt,signal_date=signal_date,state=state,target=target,pos=pos,qty=qty,cash=cash,receivable=sum(due.values()),nav=nav,ret=nav/last-1,error=err,gross_turn=sum(x["qty"]*x["price"] for x in today),fees=sum(x["fee"] for x in today)));last=nav
 return pd.DataFrame(rows),pd.DataFrame(orders),pd.DataFrame(decisions)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_global_vol_curve_regime_20270102"
 x=module(src/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,_=m.load(r);meta=x.repair_sources(r,o,cl,bars,q);pd.testing.assert_frame_equal(pd.read_csv(o/"source_recovery.csv"),pd.read_csv(src/"source_recovery.csv"));us,_=x.curve(r,src);F=x.features(adj,us)
 old=pd.read_csv(src/"daily.csv",dtype={"pos":str,"target":str}).fillna({"pos":"","target":""})
 R=[];O=[];S=[];K=[];D=[];P=[];N=0
 for offset in (0,5):
  W=x.plan(adj,F,"mapped",offset);G=prequential(adj,W,bars,q);cut=1000
  g2=prequential(adj.iloc[:cut],W.iloc[:cut],{c:v[:cut] for c,v in bars.items()},{c:v[:cut] for c,v in q.items()})
  pd.testing.assert_frame_equal(G.loc[g2.index],g2)
  changed=adj.copy();changed.iloc[cut:]*=1.2;g3=prequential(changed,W,bars,q);pd.testing.assert_frame_equal(G.loc[g2.index],g3.loc[g2.index])
  gg=G.reset_index();gg["offset"]=offset;P.append(gg)
  for cap in (30000,50000):
   for pressure in (False,True):
    paths={}
    for policy in POLICIES:
     if policy in ("plain","cost","cost_mean","persist","retain"):
      v,b,d=execute_gate(cl,W,bars,acts,q,cap,pressure,policy,G)
      assert (d.target.ne("")==d.proposed.ne("")).all()
      if policy=="plain":
       prior=old[(old.offset==offset)&(old.capital==cap)&(old.pressure==pressure)&(old.policy=="mapped")]
       cols=["date","signal_date","state","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"]
       pd.testing.assert_frame_equal(v[cols].reset_index(drop=True),prior[cols].reset_index(drop=True),check_exact=False,rtol=1e-10,atol=1e-10);N+=len(v)
     else:
      v,b=x.execute(cl,x.plan(adj,F,policy,offset),bars,acts,q,cap,pressure)
      d=pd.DataFrame()
     key=dict(offset=offset,capital=cap,pressure=pressure,policy=policy);paths[policy]=v.set_index("date").ret
     for z in (v,b,d):
      for n,k in key.items():z[n]=k
     R.append(v);O.append(b);D.append(d)
     for period,z in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(z),turnover=z.gross_turn.sum()/cap,fees=z.fees.sum()/cap,active=(z.qty>0).mean()))
    for policy in ("cost","cost_mean","persist","retain"):
     for control in ("plain","same300","same500","passive300","passive500","retain"):
      if policy==control:continue
      d=np.log1p(paths[policy])-np.log1p(paths[control])
      for period,z in [("all",d),("pre2024",d[d.index<"2024-01-01"]),("2024+",d[d.index>="2024-01-01"]),("2026",d[d.index>="2026-01-01"])]:
       v=z.groupby(z.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];a0=v[ix].sum(1)
       K.append(dict(offset=offset,capital=cap,pressure=pressure,period=period,policy=policy,control=control,months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(a0,.025),hi=np.quantile(a0,.975)))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D);P=pd.concat(P)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 assert all(not x.latest_maturity or x.latest_maturity<=x.signal_date for x in P.itertuples())
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("prequential",P)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),days=len(A),fills=len(B),exact_plain_rows=N,decisions=len(D),matured_models=len(P),prefix=True,future_mutation=True,maxerr=float(A.error.max()),source_exact=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&S.pressure&(S.period.isin(["all","2024+"]))].round(4).to_string(index=False));print(D[(D.capital==50000)&D.pressure].groupby(["offset","policy","reason"]).size().to_string())
if __name__=="__main__":main()

