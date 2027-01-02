"""Study492: fully invested domestic credit-spread small/large ETF rotation."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
P=("style","inverse","bank_style","lagged","momentum","passive300","passive500","equal")
STEP=20
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def plan(A,F,off,p):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=A.index)
 t=pd.Series(np.where(F.credit_high,"510300","510500"),index=A.index)
 if p=="inverse":t=pd.Series(np.where(F.credit_high,"510500","510300"),index=A.index)
 elif p=="bank_style":t=pd.Series(np.where(F.bank_high,"510300","510500"),index=A.index)
 elif p=="lagged":t=t.shift(STEP,fill_value="510300")
 elif p=="momentum":t=A[list(CODES)].pct_change(60).fillna(0).idxmax(axis=1)
 elif p=="passive300":t[:]="510300"
 elif p=="passive500":t[:]="510500"
 elif p!="style":raise ValueError(p)
 if p not in ("passive300","passive500","momentum"):t.loc[~F.valid]="510300"
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=t.where(valid,""),valid=valid),index=A.index)
def proxy(data,F,acts,cap,slip):
 idx=F.index.tolist();first=int(np.flatnonzero(F.valid)[0]);a={c:data[c].loc[idx] for c in CODES}
 op={c:a[c].open.to_numpy(float) for c in CODES};cl={c:a[c].close.to_numpy(float) for c in CODES};vol={c:a[c].volume.to_numpy(float) for c in CODES}
 cash=float(cap);qty=0;pos="";target="";signal="";last=float(cap);due={};rows=[];orders=[]
 for i in range(first+1,len(idx)):
  dt=idx[i]
  if pos and dt in acts[pos]:
   div,split,pay=acts[pos][dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  if (i-first-1)%STEP==0:target=F.state_target.iloc[i-1];signal=idx[i-1]
  before_cash=cash;before_qty=qty;today=[]
  for _ in range(2):
   if pos and pos!=target:c=pos;side=-1
   elif target and not pos:c=target;side=1
   else:break
   if min(vol[c][i],vol[c][i-1],op[c][i])<=0:break
   capacity=int(vol[c][i-1]*.005)//100*100
   if side<0:
    price=max(.001,math.floor(op[c][i]*(1-slip)*1000+1e-8)/1000);n=min(qty,capacity)
    if n<qty:n=n//100*100
   else:
    price=math.ceil(op[c][i]*(1+slip)*1000-1e-8)/1000;n=min(capacity,int(cash/(price*100))*100)
    while n>0 and n*price+max(5,n*price*.0003)+n*price*.0015>cash:n-=100
   if not n:break
   fee=max(5,n*price*.0003)+n*price*.0015;cash-=side*n*price+fee;qty+=side*n
   pos=c if qty else ""
   order=dict(date=dt,signal_date=signal,code=c,qty=n,side=side,price=price,fee=fee,cash=cash,capacity=capacity)
   orders.append(order);today.append(order)
  err=max(abs(cash-(before_cash+sum(-z["side"]*z["qty"]*z["price"]-z["fee"] for z in today))),abs(qty-(before_qty+sum(z["side"]*z["qty"] for z in today))))
  assert err<1e-6 and cash>=-1e-6 and qty>=0 and bool(pos)==bool(qty)
  nav=cash+sum(due.values())+(qty*cl[pos][i] if pos else 0.);assert nav>0
  rows.append(dict(date=dt,signal_date=signal,target=target,pos=pos,qty=qty,cash=cash,receivable=sum(due.values()),nav=nav,ret=nav/last-1,error=err,gross_turn=sum(z["qty"]*z["price"] for z in today),fees=sum(z["fee"] for z in today)));last=nav
 return pd.DataFrame(rows),pd.DataFrame(orders)
def equal(a,b,cap):
 assert a.date.equals(b.date)
 z=a.copy();cols=["cash","receivable","nav","gross_turn","fees","qty"]
 for c in cols:z[c]=a[c]+b[c]
 z["error"]=np.maximum(a.error,b.error);z["ret"]=z.nav/np.r_[float(cap),z.nav.to_numpy()[:-1]]-1
 z["pos"]=np.where(a.qty>0,"300","")+np.where(b.qty>0,"/500","");z["target"]="equal"
 return z
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 g=module(r/"dot_v2_chinabond_credit_flight_20270102"/"strategy.py");old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py")
 V=pd.read_csv(r/"dot_v2_chinabond_curve_official_20270102"/"wide_daily.csv");v=g.market(V);cut=V.index[V.date=="2023-01-03"][0];pd.testing.assert_frame_equal(v.iloc[:cut],g.market(V.iloc[:cut]));T=V.copy();T.loc[cut:,"y5_corp_aaa"]=100;pd.testing.assert_frame_equal(v.iloc[:cut],g.market(T).iloc[:cut])
 data0,A0,ac0,audit=old.prepare(r,r/"dot_v2_older_independent_source_20270102");audit.to_csv(o/"older_source_audit.csv",index=False);A0=A0.loc[A0.index<="2019-12-31",list(CODES)]
 cl,A1,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);A1=A1[list(CODES)]
 data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 R=[];O=[];S=[];K=[];D=[];CAL=[];actual={};exact=0
 for source,A,data,ac in [("old_proxy",A0,data0,ac0),("recent_actual",A1,None,ac1),("recent_proxy",A1,data1,ac1)]:
  F=g.features(v,A)
  for off in range(STEP):
   W={p:plan(A,F,off,p) for p in P if p!="equal"};first=int(np.flatnonzero(W["style"].valid)[0]);n=min(len(A)-1,900)
   for p,s in W.items():pd.testing.assert_frame_equal(s.iloc[:n],plan(A.iloc[:n],F.iloc[:n],off,p));assert s.state_target.ne("").equals(s.valid)
   for i in range(first,len(A)-1,STEP):D.append(dict(source=source,offset=off,date=A.index[i],state=F.state.iloc[i],**{p:s.state_target.iloc[i] for p,s in W.items()}))
   for cap in (30000,50000):
    for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
     paths={};pols=P if source!="recent_proxy" else ("style","passive300","passive500","equal")
     def run(s,n):
      return x.execute(cl,s,bars,ac,q,n,True,step=STEP) if data is None else proxy(data,s,ac,n,slip)
     for p in pols:
      if p=="equal":
       aa,ab=run(W["passive300"],cap//2);bb,bo=run(W["passive500"],cap-cap//2);u=equal(aa,bb,cap);b=pd.concat([ab,bo],ignore_index=True);b["sleeve"]=np.repeat(["300","500"],[len(ab),len(bo)])
      else:u,b=run(W[p],cap)
      if data is not None and p in ("passive300","passive500"):
       c="510300" if p=="passive300" else "510500";a0,_=base.simulate(data[c],W[p],ac[c],c,cap,set(range(first,len(A)-1,STEP)),slip);cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
      key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p);paths[p]=u.set_index("date").ret
      for k,j in key.items():u[k]=j;b[k]=j
      R.append(u);O.append(b)
      for win,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
       f=u if start is None else u[u.date>=start];S.append(dict(**key,window=win,**base.stats(f,cap),turnover=f.gross_turn.sum()/cap))
      k0=(off,cap,p)
      if source=="recent_actual":actual[k0]=paths[p]
      if source=="recent_proxy":
       aa=actual[k0];assert aa.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+aa)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=aa.corr(paths[p])))
     for p in pols[1:]:
      aa=paths["style"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
       mask=np.ones(len(aa),bool) if start is None else aa.index>=start;K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
  print(source,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["source","capital","slip","window","policy"]):
  T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["source","capital","slip","window","control"]):
  T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("proxy_calibration",CAL),("phase_summary",T)]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),exact_proxy_passive_rows=exact,prefix_future_mutation=True,source_sha=sha(r/"dot_v2_chinabond_curve_official_20270102"/"curve_daily.csv"),older_proxy_not_actual=True,phase_count=STEP,equal_two_separate_sleeves=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
