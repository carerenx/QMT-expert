"""Study521: online conditional size premium estimation with matured labels."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
P=("adaptive","blind","trend_only","vol_only","inverse","momentum","risk_parity","equal_band","equal_hold","large75_hold")
STEP=20;BAND=.10;GRID=np.r_[575:691:5,785:901:5]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def engine_features(A):
 r=np.log(A[list(CODES)]/A[list(CODES)].shift(1));a=r.iloc[:,0];b=r.iloc[:,1]
 va=a.rolling(60).var();vb=b.rolling(60).var();co=a.rolling(60).cov(b);corr=co/np.sqrt(va*vb)
 rp=np.sqrt(vb)/(np.sqrt(va)+np.sqrt(vb));c=.5*co;mv=(vb-c)/(va+vb-2*c)
 F=pd.DataFrame(dict(corr=corr,parity=rp.clip(.25,.75),minvar=mv.clip(.25,.75)),index=A.index)
 F["valid"]=F.notna().all(axis=1);F["common"]=F["corr"]>=.8;F["adaptive"]=np.where(F.common,F.minvar,F.parity)
 return F
def features(A):
 F=engine_features(A);v=np.log(A[list(CODES)]);r=v.diff().mean(axis=1);tr=r.rolling(60).sum();vol20=r.rolling(20).std();vol60=r.rolling(60).std()
 trendy=(tr>0).to_numpy();hot=(vol20>vol60).to_numpy();valid=F.valid.to_numpy();state=2*trendy.astype(int)+hot.astype(int);rel=(v.iloc[:,0]-v.iloc[:,1]).to_numpy()
 samples=np.zeros(len(F),int);all_n=np.zeros(len(F),int);mu=np.zeros(len(F));tt=np.zeros(len(F));W={p:np.full(len(F),.5) for p in ("adaptive","blind","trend_only","vol_only","momentum")}
 for i in np.flatnonzero(valid):
  ids=np.arange(i-STEP,max(-1,i-36*STEP-1),-STEP);ids=ids[(ids>=0)&valid[np.maximum(ids,0)]]
  y=rel[ids+STEP]-rel[ids];assert np.all(ids+STEP<=i)
  good=np.isfinite(y);ids=ids[good];y=y[good];all_n[i]=len(y)
  if len(y)<12:continue
  sd=float(y.std(ddof=1))
  if not np.isfinite(sd) or sd<1e-9:continue
  for p,mask in (("adaptive",state[ids]==state[i]),("blind",np.ones(len(ids),bool)),("trend_only",trendy[ids]==trendy[i]),("vol_only",hot[ids]==hot[i])):
   yy=y[mask];n=len(yy)
   if p=="adaptive":samples[i]=n
   if n<6:continue
   average=float(yy.mean());t=(average*n/(n+8))/(sd/np.sqrt(n));W[p][i]=.5+.25*np.tanh(t)
   if p=="adaptive":mu[i]=average;tt[i]=t
  W["momentum"][i]=.75 if rel[i]>rel[i-60] else .25
 for p,w in W.items():F[p]=w
 F["state"]=state;F["samples"]=samples;F["all_n"]=all_n;F["mean_label"]=mu;F["shrunk_t"]=tt
 return F
def targets(F,p):
 if p in ("adaptive","blind","trend_only","vol_only","momentum"):w=F[p]
 elif p=="inverse":w=1-F.adaptive
 elif p=="risk_parity":w=F.parity
 elif p=="large75_hold":w=pd.Series(.75,index=F.index)
 else:w=pd.Series(.5,index=F.index)
 return np.c_[w,1-w]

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
   desired0=des[i-1];assert np.isfinite(desired0).all() and abs(desired0.sum()-1)<1e-12
   trigger=not initialized or (not p.endswith("_hold") and (p.endswith("_monthly") or np.max(abs(w-desired0))>BAND))
   if trigger:desired=desired0.copy();signal=dates[i-1];pending=i+2;target=None
   dec.append(dict(date=dt,signal_date=dates[i-1],common_state=bool(F.common.iloc[i-1]),corr=float(F["corr"].iloc[i-1]),market_state=int(F.state.iloc[i-1]),matured_state_samples=int(F.samples.iloc[i-1]),matured_all_samples=int(F.all_n.iloc[i-1]),shrunk_t=float(F.shrunk_t.iloc[i-1]),desired300=desired0[0],prior300=w[0],prior500=w[1],trigger=trigger))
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
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");older=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py")
 data0,A0,ac0,audit=older.prepare(r,r/"dot_v2_older_independent_source_20270102");A0=A0.loc[A0.index<="2019-12-31"];audit.to_csv(o/"older_source_audit.csv",index=False)
 cl,A1,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 R=[];O=[];D=[];S=[];K=[];CAL=[];actual={};exact=0;changed=[]
 prior=pd.read_csv(r/"dot_v2_equity_common_risk_budget_init_repair_20270102"/"daily.csv",usecols=["source","offset","capital","slip","policy","date","nav","qty300","qty500","cash","fees","ret"],low_memory=False)
 for source,A,data,ac in [("old_proxy",A0,data0,ac0),("recent_actual",A1,None,ac1),("recent_proxy",A1,data1,ac1)]:
  F=features(A);cut=500;pd.testing.assert_frame_equal(F.iloc[:cut],features(A.iloc[:cut]));u=A.copy();u.iloc[cut:]*=50;pd.testing.assert_frame_equal(F.iloc[:cut],features(u).iloc[:cut])
  for off in range(STEP):
   for cap in (30000,50000):
    for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
     paths={};pols=P if source!="recent_proxy" else ("adaptive","blind","equal_hold","large75_hold")
     for p in pols:
      u,b,d=simulate(A,F,data,cl,bars,q,ac,off,cap,slip,p);key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p)
      if p in ("risk_parity","equal_band","equal_hold","large75_hold"):
       aa=prior[(prior.source==source)&(prior.offset==off)&(prior.capital==cap)&(prior.slip==slip)&(prior.policy==p)].reset_index(drop=True);cols=["date","nav","qty300","qty500","cash","fees","ret"];assert u.date.equals(aa.date)
       pd.testing.assert_frame_equal(u[cols],aa[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
      paths[p]=u.set_index("date").ret
      for k,v in key.items():u[k]=v;b[k]=v;d[k]=v
      R.append(u);O.append(b);D.append(d)
      for win,mask in [("all",np.ones(len(u),bool)),("early",u.date<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",u.date>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:
       a=u[mask];S.append(dict(**key,window=win,**base.stats(a,cap),turnover=a.gross_turn.sum()/cap,mean300=a.w300.mean(),mean_cash=(a.cash/a.nav).mean(),annual_vol=a.ret.std()*np.sqrt(244),rebalances=int(a.trigger.sum())))
      key0=(off,cap,p)
      if source=="recent_actual":actual[key0]=paths[p]
      if source=="recent_proxy":
       a=actual[key0];assert a.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+a)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=a.corr(paths[p])))
     for p in pols[1:]:
      aa=paths["adaptive"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",aa.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
  print(source,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["source","capital","slip","window","policy"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median(),mean300=f.mean300.median(),mean_cash=f.mean_cash.median(),annual_vol=f.annual_vol.median(),rebalances=f.rebalances.median()))
 for key,f in K.groupby(["source","capital","slip","window","control"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T),("proxy_calibration",CAL),("unused",pd.DataFrame())]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,old_proxy_not_actual=True,phases=STEP,multi_asset_exact_integer_ledger=True,exact_513_rows=exact,matured_labels_only=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()


