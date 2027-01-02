"""Study532 cloud daily opening-proxy only: offshore RMB ordinary facility usage state."""
from pathlib import Path
import argparse,math,json,hashlib
import pandas as pd,numpy as np
CODES=("510300","510500")
P=("mapped","intraday_only","overnight_only","inverse","lagged","momentum","fixed300","fixed500","equal")
def proxy(data,F,acts,cap,slip,schedule):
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
  if (i-1) in schedule:target=F.state_target.iloc[i-1];signal=idx[i-1]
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

def pair(a,b):
 d=np.log1p(a)-np.log1p(b);v=d.groupby(d.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];z=v[ix].sum(1)
 return dict(log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),months=n)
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
def feature(v):
 v=v.set_index("date").sort_index();assert v.index.is_unique
 cols=lambda k:[k+"_at_"+t for t in ("0900","1100","1400","1600")]
 a=v[cols("intraday_repo")];b=v[cols("overnight_repo")]
 x=np.log1p(a.max(axis=1).where(a.notna().all(axis=1)&v.valid)).rolling(20,min_periods=20).mean()
 y=np.log1p(b.max(axis=1).where(b.notna().all(axis=1)&v.valid)).rolling(20,min_periods=20).mean()
 return pd.DataFrame(dict(balance=x-x.shift(1).rolling(60,min_periods=60).median(),rate=y-y.shift(1).rolling(60,min_periods=60).median()),index=v.index)
def plan(A,F,off):
 idx=A.index;cur={p:"510300" for p in ("mapped","intraday_only","overnight_only","momentum")};cur["inverse"]="510500";prev="510300";rows=[]
 for mon in sorted(set(idx.str[:7])):
  i=idx.searchsorted(mon+"-01",side="left")+off
  if i>=len(idx)-1 or idx[i][:7]!=mon:continue
  source_idx=F.index.searchsorted(idx[i],side="left")-1
  if source_idx<0:continue
  known=F.index[source_idx];row=F.iloc[source_idx]
  stale=(pd.Timestamp(idx[i])-pd.Timestamp(known)).days>7
  if not rows and (stale or not (np.isfinite(row.balance) and np.isfinite(row.rate))):continue
  if not stale and np.isfinite(row.balance) and np.isfinite(row.rate):
   if row.balance>0 and row.rate>0:cur["mapped"]="510300";cur["inverse"]="510500"
   elif row.balance<0 and row.rate<0:cur["mapped"]="510500";cur["inverse"]="510300"
   if row.balance>0:cur["intraday_only"]="510300"
   elif row.balance<0:cur["intraday_only"]="510500"
   if row.rate>0:cur["overnight_only"]="510300"
   elif row.rate<0:cur["overnight_only"]="510500"
  if i>=60:cur["momentum"]=A.pct_change(60).iloc[i].idxmax()
  rows.append(dict(index=i,date=idx[i],source_month=mon,known_date=known,stale=stale,intraday_activity=row.balance,overnight_activity=row.rate,**cur,lagged=prev,fixed300="510300",fixed500="510500"));prev=cur["mapped"]
 E=pd.DataFrame(rows);Q=set(E["index"]);w={}
 for p in P[:-1]:
  t=pd.Series("",index=idx);t.loc[E.date]=E[p].to_numpy();w[p]=pd.DataFrame(dict(state_target=t,valid=np.arange(len(idx))>=E["index"].iloc[0]),index=idx)
 assert (E.known_date<E.date).all();return w,Q,E
def main():
 p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--daily",type=Path,required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();o=q.out;v=pd.read_csv(q.source);assert len(v)==2510;F=feature(v);dt,A,ac=inputs(q.daily);R=[];O=[];S=[];K=[];D=[]
 v2=v.copy();v2.loc[v2.date>"2018-01-01","intraday_repo_at_1600"]*=10;v2.loc[v2.date>"2018-01-01","overnight_repo_at_1600"]+=1000;pd.testing.assert_frame_equal(F.loc[:"2018-01-01"],feature(v2).loc[:"2018-01-01"])
 for source,mask in (("older_proxy",A.index<"2020-01-01"),("recent_proxy",A.index>="2020-01-01")):
  B=A.loc[mask];data={c:dt[c].loc[B.index] for c in CODES}
  for off in range(5):
   W,Q,E=plan(B,F,off);E["source"]=source;E["offset"]=off;D.append(E)
   for cap in (30000,50000):
    for slip in (.0015,.003):
     paths={}
     for p in P:
      if p=="equal":
       u1,o1=proxy(data,W["fixed300"],ac,cap//2,slip,Q);u2,o2=proxy(data,W["fixed500"],ac,cap-cap//2,slip,Q);u=equal(u1,u2,cap);order=pd.concat([o1,o2],ignore_index=True)
      else:u,order=proxy(data,W[p],ac,cap,slip,Q)
      key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p);paths[p]=u.set_index("date").ret
      for k,w in key.items():u[k]=w;order[k]=w
      R.append(u);O.append(order)
      for win,mask2 in (("all",np.ones(len(u),bool)),("early",u.date<("2019-01-01" if source=="older_proxy" else "2025-01-01")),("late",u.date>=("2019-01-01" if source=="older_proxy" else "2025-01-01"))):
       w=u[mask2];curve=(1+w.ret).cumprod();S.append(dict(**key,window=win,net=float(curve.iloc[-1]-1),dd=float((curve/curve.cummax()-1).min()),fees=w.fees.sum()/cap,turnover=w.gross_turn.sum()/cap))
     for p in P[1:]:
      aa=paths["mapped"];bb=paths[p]
      for win,mask2 in (("all",np.ones(len(aa),bool)),("early",aa.index<("2019-01-01" if source=="older_proxy" else "2025-01-01")),("late",aa.index>=("2019-01-01" if source=="older_proxy" else "2025-01-01"))):K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**pair(aa[mask2],bb[mask2])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True)
 assert (R.error<1e-6).all() and (R.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for name,f in (("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D)):f.to_csv(o/(name+".csv"),index=False)
 T=S.groupby(["source","capital","slip","window","policy"])[["net","dd","fees","turnover"]].median().reset_index();T.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),actual_minute=False,one_vendor_proxy_only=True,source_sha=hashlib.sha256(q.source.read_bytes()).hexdigest(),prefix_mutation=True,strict_prior_hk_date=True,stale_fail_closed=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

