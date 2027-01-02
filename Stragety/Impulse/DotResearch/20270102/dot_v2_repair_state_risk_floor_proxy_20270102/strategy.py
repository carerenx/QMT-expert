"""Study539 repair-state exposure floor risk-to-decision exploratory proxy."""
from pathlib import Path
import argparse,hashlib,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
STEP=20;BAND=.10;GRID=np.r_[575:691:5,785:901:5]
P=("repair","vanilla","floor75","recovery_only","inverse","standard","static75","equal_hold","oracle_matched")
def feat(A,OH,Q):
 lr=np.log(A[list(CODES)]).diff();port=np.log1p(A[list(CODES)].pct_change().mean(axis=1,skipna=False));close=port.rolling(60,min_periods=60).std()*np.sqrt(244);ew=np.sqrt(port.pow(2).ewm(alpha=.06,adjust=False,min_periods=60).mean()*244)
 qs=pd.Series(True,index=A.index)
 for c in CODES:qs&=Q[c]
 qs&=qs.shift(1,fill_value=False)
 V={};k=.34/(1.34+61/59)
 for c in CODES:
  w=OH[c].loc[A.index];o,h,l,cl=[w[col].astype(float) for col in ("open","high","low","close")];ref=cl/np.exp(lr[c]);ok=qs&(o>0)&(h>=pd.concat([o,cl],axis=1).max(axis=1))&(l<=pd.concat([o,cl],axis=1).min(axis=1))&(l>0)&(cl>0)&(ref>0)
  overnight=np.log(o/ref).where(ok);oc=np.log(cl/o).where(ok);rs=(np.log(h/o)*np.log(h/cl)+np.log(l/o)*np.log(l/cl)).where(ok)
  assert (rs.dropna()>=-1e-12).all()
  V[c]=overnight.rolling(60,min_periods=55).var()+k*oc.rolling(60,min_periods=55).var()+(1-k)*rs.rolling(60,min_periods=55).mean()
 corr=lr[CODES[0]].where(qs).rolling(60,min_periods=55).corr(lr[CODES[1]].where(qs));a,b=V[CODES[0]],V[CODES[1]]
 yz=np.sqrt((a+b+2*corr*np.sqrt(a*b)).clip(lower=0)*244/4)
 return pd.DataFrame(dict(close60=close,ewma=ew,yz=yz),index=A.index)
def features(A,OH,Q):
 r=A.pct_change().mean(axis=1,skipna=False);l=np.log1p(r);ew=np.sqrt(l.pow(2).ewm(alpha=.06,adjust=False,min_periods=60).mean()*244);std=l.rolling(60,min_periods=60).std()*np.sqrt(244)
 ret20=np.expm1(l.rolling(20,min_periods=20).sum());ret5=np.expm1(l.rolling(5,min_periods=5).sum())
 F=pd.DataFrame(dict(ewma=ew,total=std,r20=ret20,r5=ret5),index=A.index);F["valid"]=F.notna().all(axis=1);F["repair"]=(F.r20<=-.10)&(F.r5>0);F["recovery"]=F.r5>0
 F["base"]=(.20/F.ewma.replace(0,np.nan)).fillna(1).clip(.25,1);F["downside"]=F.ewma
 return F
def targets(F,p):
 b=F.base
 if p=="repair":w=pd.Series(np.where(F.repair,np.maximum(b,.75),b),index=F.index)
 elif p=="vanilla":w=b
 elif p=="floor75":w=b.clip(lower=.75)
 elif p=="recovery_only":w=pd.Series(np.where(F.recovery,np.maximum(b,.75),b),index=F.index)
 elif p=="inverse":w=pd.Series(np.where(~F.repair,np.maximum(b,.75),b),index=F.index)
 elif p=="standard":w=(.20/F.total.replace(0,np.nan)).fillna(1).clip(.25,1)
 elif p=="oracle_matched":w=F.oracle
 elif p=="static75":w=pd.Series(.75,index=F.index)
 else:w=pd.Series(1.,index=F.index)
 return np.c_[w/2,w/2]
def fee(n,p):return max(5.,n*p*.0003)+n*p*.0015
def good(b):
 return bool(np.isfinite(b).all() and b[4]>0 and b[2]>.001 and b[2]<=b[3]<=b[1] and b[2]-.002<=b[5]/b[4]<=b[1]+.002)
def simulate(A,F,data,cl,bars,q,acts,off,cap,slip,p):
 dates=A.index.tolist();first=int(np.flatnonzero(F.valid)[0])+off;valid=F.valid.to_numpy();des=targets(F,p)
 if data is None:
  C=cl[list(CODES)].loc[dates].to_numpy(float);M=np.stack([bars[c] for c in CODES],axis=1);Q=np.stack([q[c] for c in CODES],axis=1)
 else:
  d={c:data[c].loc[dates] for c in CODES};C=np.stack([d[c].close.to_numpy(float) for c in CODES],axis=1);OP=np.stack([d[c].open.to_numpy(float) for c in CODES],axis=1);VOL=np.stack([d[c].volume.to_numpy(float) for c in CODES],axis=1)
 qty=np.zeros(2,np.int64);cash=float(cap);due={};last=float(cap);rows=[];orders=[];dec=[];pending=-1;target=None;signal="";desired=None;initialized=False
 for i in range(first+1,len(dates)):
  dt=dates[i];trigger=False
  if (i-first-1)%STEP==0:
   nav0=cash+sum(due.values())+qty@C[i-1];w=qty*C[i-1]/nav0
   desired0=des[i-1];assert np.isfinite(desired0).all() and 0.25-1e-12<=desired0.sum()<=1+1e-12
   trigger=not initialized or (not p.endswith("_hold") and (p.endswith("_monthly") or (np.max(abs(w-desired0))>BAND or abs(w.sum()-desired0.sum())>BAND)))
   if trigger:desired=desired0.copy();signal=dates[i-1];pending=i+2;target=None
   dec.append(dict(date=dt,signal_date=dates[i-1],ewma_vol=float(F.ewma.iloc[i-1]),total_vol=float(F.total.iloc[i-1]),repair_state=bool(F.repair.iloc[i-1]),r20=float(F.r20.iloc[i-1]),r5=float(F.r5.iloc[i-1]),desired_equity=desired0.sum(),desired300=desired0[0],prior300=w[0],prior500=w[1],trigger=trigger))
  for k,c in enumerate(CODES):
   if dt in acts[c] and qty[k]:
    div,split,pay=acts[c][dt]
    if div:due[pay]=due.get(pay,0.)+int(qty[k])*div
    if split!=1:
     qty[k]=math.ceil(qty[k]*split-1e-8)
     if target is not None and i<=pending:target[k]=int(math.floor(target[k]*split/100))*100
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  before_cash=cash;before_qty=qty.copy();sellable=qty.copy();today=[]
  if i<=pending:
   if data is None:
    ok=np.array([Q[i,k] and good(M[i,k,0]) for k in range(2)])
    marks=M[i,:,0,3].copy()
   else:
    ok=(VOL[i]>0)&(VOL[i-1]>0)&(OP[i]>0);marks=OP[i]
   if target is None and ok.all():
    target=np.floor((cash+sum(due.values())+qty@marks)*desired/(marks*100)).astype(np.int64)*100
   if target is not None:
    for bar in (range(1,8) if data is None else range(1)):
     for side in (-1,1):
      seq=range(2) if side<0 else sorted(range(2),key=lambda k:-(target[k]-qty[k])*C[i-1,k])
      for k in seq:
       delta=int(target[k]-qty[k])
       if side*delta<=0 or not ok[k]:continue
       if data is None:
        a,b=M[i,k,bar-1],M[i,k,bar]
        if not good(a) or not good(b):continue
        capacity=int(min(a[4],b[4])*.005);px=round(float(b[2] if side<0 else b[1]),3)
       else:
        capacity=int(VOL[i-1,k]*.005);px=max(.001,math.floor(OP[i,k]*(1-slip)*1000+1e-8)/1000) if side<0 else math.ceil(OP[i,k]*(1+slip)*1000-1e-8)/1000
       if side<0:
        n=min(-delta,int(sellable[k]),capacity)
        if n!=qty[k]:n=n//100*100
       else:
        n=min(delta,capacity//100*100,int(cash/(px*100))*100);n=n//100*100
        while n>0 and n*px+fee(n,px)>cash+1e-8:n-=100
       if n<=0:continue
       f=fee(n,px);qty[k]+=side*n;cash-=side*n*px+f
       if side<0:sellable[k]-=n
       assert cash>=-1e-6 and qty[k]>=0 and sellable[k]>=0 and n<=capacity and signal<dt and (side<0 or n%100==0)
       b=dict(date=dt,signal_date=signal,code=CODES[k],side=side,qty=n,price=px,fee=f,cash=cash,capacity=capacity);today.append(b);orders.append(b)
    if np.array_equal(qty,target):pending=-1
  if not initialized and (qty>0).all():initialized=True
  checkq=before_qty.copy();checkc=before_cash
  for b in today:
   k=CODES.index(b["code"]);checkq[k]+=b["side"]*b["qty"];checkc-=b["side"]*b["qty"]*b["price"]+b["fee"]
  err=max(abs(cash-checkc),float(abs(qty-checkq).max()));assert err<1e-6
  nav=cash+sum(due.values())+qty@C[i];assert nav>0
  weight=qty*C[i]/nav;rows.append(dict(date=dt,nav=nav,ret=nav/last-1,cash=cash,receivable=sum(due.values()),qty=int(qty.sum()),qty300=int(qty[0]),qty500=int(qty[1]),w300=weight[0],w500=weight[1],error=err,gross_turn=sum(x["qty"]*x["price"] for x in today),fees=sum(x["fee"] for x in today),trigger=trigger));last=nav
 return pd.DataFrame(rows),pd.DataFrame(orders),pd.DataFrame(dec)

def inputs(root):
 a=pd.read_csv(root/"actions_parsed.csv",dtype={"code":str});e=pd.read_csv(root/"actions_effective.csv",dtype={"code":str});d={c:pd.read_csv(root/(c+"_daily.csv")).set_index("date") for c in CODES};idx=d["510300"].index
 assert set(idx)-set(d["510500"].index)=={"2015-04-13","2015-04-14"} and not (set(d["510500"].index)-set(idx))
 actions={};A={}
 for c in CODES:
  w=d[c].reindex(idx);w["volume"]=w.volume_lot.fillna(0)*100
  for k in ("open","close","high","low"):w[k]=w[k].ffill()
  ac={}
  for x in a[(a.code==c)&(a.date>="2015-01-01")&(a.date<="2026-12-31")].itertuples():
   eff=e[(e.code==c)&(e.reported==x.date)]
   dt=eff.iloc[0].effective if len(eff) else x.date;split=float(eff.iloc[0].split if len(eff) else x.split)
   if c=="510500" and x.date=="2015-04-14":dt="2015-04-15"
   assert dt in idx;ac[dt]=(float(x.cash),split,str(x.payment))
  close=w.close.to_numpy();ref=(np.r_[close[0],close[:-1]]-np.array([ac.get(dt,(0,1,""))[0] for dt in idx]))/np.array([ac.get(dt,(0,1,""))[1] for dt in idx]);assert (ref>0).all()
  adj=np.cumprod(close/ref);assert np.max(abs(np.diff(np.log(adj))))<.25
  A[c]=adj;d[c]=w;actions[c]=ac
 return d,pd.DataFrame(A,index=idx),actions

def pair(a,b):
 d=np.log1p(a)-np.log1p(b);v=d.groupby(d.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];z=v[ix].sum(1)
 return dict(log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),months=n)
def stats(a,cap):
 r=a.ret;v=(1+r).cumprod();av=r.std()*np.sqrt(244);annual=float(v.iloc[-1]**(244/len(r))-1)
 return dict(net=float(v.iloc[-1]-1),annual=annual,vol=av,sharpe=float(r.mean()/r.std()*np.sqrt(244)) if r.std()>0 else np.nan,dd=float((v/v.cummax()-1).min()),fees=a.fees.sum()/cap,turnover=a.gross_turn.sum()/cap,mean_equity=(a.w300+a.w500).mean(),target_error=abs(av-.20),triggers=int(a.trigger.sum()))
def main():
 p=argparse.ArgumentParser();p.add_argument("--daily",type=Path,required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();o=q.out;data,A,ac=inputs(q.daily)
 R=[];O=[];D=[];S=[];K=[];exact=0
 for source,mask in [("old_proxy",A.index<"2020-01-01"),("recent_proxy",A.index>="2020-01-01")]:
  B=A.loc[mask];d={c:data[c].loc[B.index] for c in CODES};Q={c:d[c].volume>0 for c in CODES};F=features(B,d,Q);cut=500;u=B.copy();u.iloc[cut:]*=11;pd.testing.assert_frame_equal(F.iloc[:cut],features(u,d,Q).iloc[:cut])
  for off in range(STEP):
   for cap in (30000,50000):
    for slip in (.0015,.003):
     paths={}
     for p0 in P:
      if p0=="oracle_matched":F["oracle"]=max(.25,min(1.,float(expo)))
      v,b,dd=simulate(B,F,d,None,None,None,ac,off,cap,slip,p0);key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p0);paths[p0]=v.set_index("date").ret
      if p0=="repair":expo=(v.w300+v.w500).mean()
      for k,z in key.items():v[k]=z;b[k]=z;dd[k]=z
      R.append(v);O.append(b);D.append(dd)
      for win,m in (("all",np.ones(len(v),bool)),("early",v.date<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",v.date>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))):S.append(dict(**key,window=win,**stats(v[m],cap)))
     for p0 in P[1:]:
      aa=paths["repair"];bb=paths[p0]
      for win,m in (("all",np.ones(len(aa),bool)),("early",aa.index<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",aa.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))):K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p0,**pair(aa[m],bb[m])))
  print(source,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all()
 for name,v in (("daily",R),("orders",O),("decisions",D),("summary",S),("paired",K)):v.to_csv(o/(name+".csv"),index=False)
 T=S.groupby(["source","capital","slip","window","policy"])[["net","annual","vol","sharpe","dd","fees","turnover","mean_equity","target_error","triggers"]].median().reset_index();T.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),target_vol=.20,prefix_mutation=True,oracle_not_executable=True,actual_minute=False,one_vendor_proxy_only=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

