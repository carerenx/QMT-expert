"""Study543: actual historical ETF exposure control using option-implied forecast blend."""
from pathlib import Path
import argparse,importlib.util,inspect,math,json,hashlib
import numpy as np,pandas as pd
PRODUCT={"IO":"510300","HO":"510050","MO":"159845"}
P=("blend","ewma","settle_blend","atm","close60","static75_hold","passive_hold","oracle_hold")
STEP=20;BAND=.10
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def actual_sources(r,o):
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py")
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py")
 cl,A,B,ac,q,au=m.load(r);x.repair_sources(r,o,cl,B,q)
 # Existing loader, only universe restricted to the single Shenzhen ETF and its exchange-prefix file.
 # The source function and transformation are preserved for reproduction.
 src=inspect.getsource(m.load)
 old='("sh."+c+"_local.csv")';new='("sz."+c+"_local.csv")'
 assert src.count(old)==1
 src=src.replace(old,new); assert src.count('["sh"+c]')==1; src=src.replace('["sh"+c]','["sz"+c]')
 ns=dict(m.__dict__);ns["CODES"]=("159845",);ns["BASE"]="159845"
 exec(compile(src,"load_159845_same_source_rules","exec"),ns)
 c2,a2,b2,ac2,q2,au2=ns["load"](r)
 (o/"loader_159845.py.txt").write_text(src,encoding="utf8")
 res={}
 for product,code in PRODUCT.items():
  if product=="MO":cc,aa,bb,acc,qq=c2,a2,b2,ac2,q2
  else:cc,aa,bb,acc,qq=cl,A,B,ac,q
  res[product]=(cc[code],aa[code],bb[code],acc[code],qq[code])
 audit=[]
 for product,code in PRODUCT.items():
  xx=res[product]
  audit.append(dict(product=product,code=code,first=xx[0].index[0],last=xx[0].index[-1],days=len(xx[0]),strict=int(xx[4].sum()),source_sha=next(z["minute_sha256"] for z in au+au2 if z["code"]==code)))
 pd.DataFrame(audit).to_csv(o/"actual_source_audit.csv",index=False)
 return res
def signals(F):
 # Forecast known from exchange published daily data; missing options falls back to causal price risk.
 X=pd.DataFrame(index=F.index)
 for p,f in [('blend','blend_close'),('ewma','ewma'),('settle_blend','blend_settle'),('atm','atm_close'),('close60','close60')]:
  v=F[f].fillna(F.ewma)
  X[p]=(.20/v).clip(.25,1.)
 X["static75_hold"]=.75;X["passive_hold"]=1.
 return X
def good(b):
 return bool(np.isfinite(b).all() and b[4]>0 and b[2]>.001 and b[2]<=b[3]<=b[1] and b[2]-.002<=b[5]/b[4]<=b[1]+.002)
def fee(n,p,stress):return max(5.,n*p*.0003)+n*p*stress
def simulate(C,B,Q,ac,W,F,off,cap,stress,p):
 dates=C.index.tolist();cp=C.to_numpy(float);w=W.to_numpy(float)
 first=off;qty=0;cash=float(cap);due={};last=float(cap);pending=-1;target=None;desired=None;signal="";initialized=False;R=[];O=[];D=[]
 for i in range(first+1,len(dates)):
  dt=dates[i];trigger=False
  if (i-first-1)%STEP==0:
   nav0=cash+sum(due.values())+qty*cp[i-1];held=qty*cp[i-1]/nav0;des=float(w[i-1]);assert .25-1e-12<=des<=1+1e-12
   trigger=not initialized or (not p.endswith("_hold") and abs(held-des)>BAND)
   if trigger:desired=des;signal=dates[i-1];pending=i+2;target=None
   D.append(dict(date=dt,signal_date=dates[i-1],iv=float(F.atm_close.iloc[i-1]),ewma=float(F.ewma.iloc[i-1]),blend=float(F.blend_close.iloc[i-1]),desired=des,held=held,trigger=trigger))
  if dt in ac and qty:
   div,split,pay=ac[dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:
    qty=math.ceil(qty*split-1e-8)
    if target is not None and i<=pending:target=math.floor(target*split/100)*100
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  bq=qty;bc=cash;sellable=qty;today=[];ok=Q[i] and good(B[i,0])
  if i<=pending and ok:
   mark=float(B[i,0,3])
   if target is None:target=math.floor((cash+sum(due.values())+qty*mark)*desired/(mark*100))*100
   for bar in range(1,8):
    delta=target-qty
    if delta==0:break
    a,b=B[i,bar-1],B[i,bar]
    if not (good(a) and good(b)):continue
    side=1 if delta>0 else -1;capacity=int(min(a[4],b[4])*.005);price=round(float(b[1] if side>0 else b[2]),3)
    if side<0:
     n=min(-delta,sellable,capacity)
     if n!=qty:n=n//100*100
    else:
     n=min(delta,capacity//100*100,int(cash/(price*100))*100);n=n//100*100
     while n>0 and n*price+fee(n,price,stress)>cash+1e-8:n-=100
    if n<=0:continue
    f=fee(n,price,stress);qty+=side*n;cash-=side*n*price+f
    if side<0:sellable-=n
    assert qty>=0 and sellable>=0 and cash>=-1e-6 and n<=capacity and signal<dt
    z=dict(date=dt,signal_date=signal,bar=bar,side=side,qty=n,price=price,fee=f,cash=cash,capacity=capacity);today.append(z);O.append(z)
   if qty==target:pending=-1
  if not initialized and qty>0:initialized=True
  qc=bq;cc=bc
  for z in today:qc+=z["side"]*z["qty"];cc-=z["side"]*z["qty"]*z["price"]+z["fee"]
  err=max(abs(qc-qty),abs(cc-cash));assert err<1e-6
  nav=cash+sum(due.values())+qty*cp[i];assert nav>0
  R.append(dict(date=dt,nav=nav,ret=nav/last-1,cash=cash,receivable=sum(due.values()),qty=qty,w=qty*cp[i]/nav,error=err,fees=sum(z["fee"] for z in today),gross_turn=sum(z["qty"]*z["price"] for z in today),trigger=trigger));last=nav
 return pd.DataFrame(R),pd.DataFrame(O),pd.DataFrame(D)
def pair(a,b):
 d=(np.log1p(a)-np.log1p(b)).groupby(a.index.str[:7]).sum().to_numpy();n=len(d)
 rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];z=d[ix].sum(1)
 return dict(log_alpha=d.sum(),trim3=np.sort(d)[:-min(3,n)].sum(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),months=n)
def stats(d,cap):
 ret=d.ret;nav=(1+ret).cumprod();v=ret.std()*np.sqrt(244)
 return dict(net=nav.iloc[-1]-1,annual=nav.iloc[-1]**(244/len(d))-1,vol=v,target_error=abs(v-.20),dd=(nav/nav.cummax()-1).min(),sharpe=ret.mean()/ret.std()*np.sqrt(244),fees=d.fees.sum()/cap,turnover=d.gross_turn.sum()/cap,mean_equity=d.w.mean(),triggers=int(d.trigger.sum()))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 base=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py")
 f,d,h1,h2=base.read(r);src=actual_sources(r,o);R=[];O=[];D=[];S=[];K=[]
 for product,code in PRODUCT.items():
  C,A,B,ac,Q=src[product];F=base.feat(d[product],f,product)
  # Product-specific first directly observed IV, plus price EWMA warm-up, without forward target.
  iv=F[["atm_close","ewma"]].notna().all(axis=1);start=F.index[np.flatnonzero(iv)[0]]
  mask=C.index>=start;C=C[mask];A=A[mask];B=B[mask];Q=Q[mask];F=F.loc[C.index]
  assert F.ewma.notna().all() and len(C)>800
  w=signals(F);cut=500;F2=F.copy();F2.iloc[cut:]*=3;pd.testing.assert_frame_equal(w.iloc[:cut],signals(F2).iloc[:cut])
  for off in range(STEP):
   for cap in (30000,50000):
    for stress in (.0015,.003):
     paths={}
     for policy in P:
      if policy=="oracle_hold":ww=pd.Series(float(np.clip(expo,.25,1.)),index=F.index)
      else:ww=w[policy]
      v,b,dec=simulate(C,B,Q,ac,ww,F,off,cap,stress,policy)
      if policy=="blend":expo=v.w.mean()
      key=dict(product=product,code=code,offset=off,capital=cap,stress=stress,policy=policy);paths[policy]=v.set_index("date").ret
      for obj in (v,b,dec):
       for k,z in key.items():obj[k]=z
      R.append(v);O.append(b);D.append(dec)
      for win,m in [("all",np.ones(len(v),bool)),("early",v.date<"2024-01-01"),("late",v.date>="2024-01-01")]:
       if m.sum()>20:S.append(dict(**key,window=win,**stats(v[m],cap)))
     for policy in P[1:]:
      aa=paths["blend"];bb=paths[policy]
      for win,m in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:
       if m.sum()>20:K.append(dict(product=product,code=code,offset=off,capital=cap,stress=stress,window=win,control=policy,**pair(aa[m],bb[m])))
  print(product,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side>0].qty%100==0).all()
 for n,z in [("daily",R),("orders",O),("decisions",D),("summary",S),("paired",K)]:z.to_csv(o/(n+".csv"),index=False)
 T=S.groupby(["product","capital","stress","window","policy"])[["net","annual","vol","target_error","dd","sharpe","fees","turnover","mean_equity","triggers"]].median().reset_index();T.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),actual_5min=True,prefix_mutation=True,feature_sha=h1,index_sha=h2,oracle_not_executable=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
