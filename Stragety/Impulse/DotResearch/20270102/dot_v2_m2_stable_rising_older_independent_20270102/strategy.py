"""Study480: frozen M2 stable/rising gate independent 2015–2019 proxy and actual calibration."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
POLICIES=("m2","passive","lagged","complement","reserve50")
GRID=np.r_[575:691:5,785:901:5]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def schedule(index,V,off):
 D=pd.Index(index);v=V.copy().sort_values("month").reset_index(drop=True);v["release_date"]=v.available_date
 v["delta"]=v.m2_yoy.diff().round(1);v.loc[v.month.isin(["2018-01","2023-01","2025-01"]),"delta"]=np.nan
 v["condition"]=~(v.delta<0)
 v["previous"]=v.condition.shift(1,fill_value=True)
 R=[]
 for k,z in enumerate(v.itertuples()):
  if k==0:continue
  j=int(D.searchsorted(z.release_date,side="right"))+off
  if j>=len(D)-1:continue
  assert D[j]>z.release_date
  R.append(dict(index=j,month=z.month,release_date=z.release_date,signal_date=D[j],state="definition_transition" if pd.isna(z.delta) else ("m2_stable_rising" if z.condition else "m2_falling"),condition=z.condition,previous=z.condition if k==1 else z.previous,m2_yoy=z.m2_yoy,delta=z.delta))
 E=pd.DataFrame(R);assert E["index"].is_unique and E["index"].is_monotonic_increasing
 return E
def active(E,p):
 if p=="m2":return E.condition.to_numpy()
 if p=="complement":return ~E.condition.to_numpy()
 if p=="lagged":return E.previous.to_numpy()
 if p in ("passive","reserve50"):return np.ones(len(E),bool)
 raise ValueError(p)
def plan(index,E,p,code):
 valid=np.arange(len(index))>=int(E["index"].iloc[0]);t=pd.Series("",index=index);state=pd.Series("warmup",index=index);t.loc[E.signal_date]=np.where(active(E,p),code,"");state.loc[E.signal_date]=E.state.to_numpy();assert np.array_equal(t.loc[E.signal_date].ne(""),active(E,p))
 return pd.DataFrame(dict(state=state,state_target=t,valid=valid),index=index)
def simulate(p,F,actions,code,cap,schedule,slip):
 first=int(np.flatnonzero(F.valid)[0]);dates=F.index.tolist();p=p.loc[dates];op=p.open.to_numpy(float);cl=p.close.to_numpy(float);vol=p.volume.to_numpy(float);cash=float(cap);qty=0;due={};last=float(cap);target=False;signal="";rows=[];orders=[]
 for i in range(first+1,len(dates)):
  dt=dates[i]
  if qty and dt in actions:
   div,split,pay=actions[dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  if i-1 in schedule:target=bool(F.state_target.iloc[i-1]);signal=dates[i-1]
  c0=cash;q0=qty;side=0;n=0;price=0.;fee=0.
  if vol[i]>0 and vol[i-1]>0 and op[i]>0:
   capacity=int(vol[i-1]*.005)//100*100
   if qty and not target:
    side=-1;price=max(.001,math.floor(op[i]*(1-slip)*1000+1e-8)/1000);n=min(qty,capacity)
    if n<qty:n=n//100*100
   elif target and qty==0:
    side=1;price=math.ceil(op[i]*(1+slip)*1000-1e-8)/1000;n=min(capacity,int(cash/(price*100))*100)
    while n>0 and n*price+max(5,n*price*.0003)+n*price*.0015>cash:n-=100
   if n:
    fee=max(5,n*price*.0003)+n*price*.0015;cash-=side*n*price+fee;qty+=side*n
    orders.append(dict(date=dt,signal_date=signal,qty=n,side=side,open_proxy=op[i],price=price,fee=fee,cash=cash))
  err=max(abs(cash-(c0-side*n*price-fee)),abs(qty-(q0+side*n)));assert err<1e-6 and cash>=-1e-6 and qty>=0
  v=cash+sum(due.values())+qty*cl[i];assert v>0
  rows.append(dict(date=dt,nav=v,ret=v/last-1,qty=qty,cash=cash,error=err,gross_turn=n*price,fees=fee));last=v
 return pd.DataFrame(rows),pd.DataFrame(orders)
def reserve(v,cap,sub):
 if sub==cap:return v
 v=v.copy();v.nav+=cap-sub;v.cash+=cap-sub;v.ret=v.nav/np.r_[float(cap),v.nav.to_numpy()[:-1]]-1;return v
def stats(v,cap):
 nav=np.cumprod(1+v.ret.to_numpy());return dict(net=nav[-1]-1,dd=float(np.min(nav/np.maximum.accumulate(np.r_[1.,nav])[1:]-1)),days=len(v),active=float((v.qty>0).mean()),fees=v.fees.sum()/cap)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 oldfile=r/"dot_v2_pboc_money_older_vintage_20270102"/"monthly_vintages_final.csv";newfile=r/"dot_v2_pboc_money_vintage_20270102"/"monthly_vintages.csv";V0=pd.read_csv(oldfile);V1=pd.read_csv(newfile);assert len(V0)==61 and len(V1)==84
 pd.testing.assert_series_equal(V0[V0.month=="2019-12"].m2_yoy.reset_index(drop=True),V1[V1.month=="2019-12"].m2_yoy.reset_index(drop=True))
 data0,adj0,ac0,audit=old.prepare(r,r/"dot_v2_older_independent_source_20270102");audit.to_csv(o/"older_source_audit.csv",index=False);adj0=adj0.loc[adj0.index<="2019-12-31"]
 cl,adj,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q)
 c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;ac1["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 real0=pd.read_csv(r/"dot_v2_m2_stable_rising_matched_20270102"/"daily.csv",dtype={"code":str,"pos":str,"target":str}).fillna({"pos":"","target":""});real0=real0[real0.policy.isin(["m2","passive","lagged"])]
 R=[];O=[];S=[];K=[];D=[];CAL=[];actual={};exact=0
 for source,index,V,data,ac in [("old_proxy",adj0.index,V0,data0,ac0),("recent_actual",cl.index,V1,None,ac1),("recent_proxy",cl.index,V1,data1,ac1)]:
  for off in (0,5):
   E=schedule(index,V,off);assert len(E)==(59 if source=="old_proxy" else 83)
   pd.testing.assert_frame_equal(E[E["index"]<599].reset_index(drop=True),schedule(index[:600],V,off).reset_index(drop=True))
   Q=set(E["index"]);E["offset"]=off;E["source"]=source;D.append(E)
   for code in CODES:
    for cap in (30000,50000):
     for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
      paths={}
      for po in POLICIES:
       W=plan(index,E,po,code);sub=cap//2 if po=="reserve50" else cap
       if source=="recent_actual":
        v,b=execute(cl,W,bars,ac,q,sub,True,schedule=Q)
        if po in ("m2","passive","lagged"):
         ctrl=po;w=real0[(real0.offset==off)&(real0.code==code)&(real0.capital==cap)&(real0.policy==ctrl)].reset_index(drop=True)
         cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(v[cols],w[cols],check_dtype=False,check_exact=False,rtol=1e-10,atol=1e-10);exact+=len(v)
       else:v,b=simulate(data[code],W,ac[code],code,sub,Q,slip)
       v=reserve(v,cap,sub);key=dict(source=source,offset=off,code=code,capital=cap,slip=slip,policy=po);paths[po]=v.set_index("date").ret
       for k,val in key.items():v[k]=val;b[k]=val
       R.append(v);O.append(b)
       for window,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        yy=v if start is None else v[v.date>=start];S.append(dict(**key,window=window,**stats(yy,cap)))
       k0=(off,code,cap,po)
       if source=="recent_actual":actual[k0]=paths[po]
       if source=="recent_proxy":
        a0=actual[k0];assert a0.index.equals(paths[po].index);CAL.append(dict(**key,actual_net=np.prod(1+a0)-1,proxy_net=np.prod(1+paths[po])-1,day_corr=a0.corr(paths[po])))
      for po in POLICIES[1:]:
       aa=paths["m2"];bb=paths[po];assert aa.index.equals(bb.index)
       for window,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        mask=np.ones(len(aa),bool) if start is None else aa.index>=start;K.append(dict(source=source,offset=off,code=code,capital=cap,slip=slip,window=window,control=po,**z.pair(aa[mask],bb[mask])))
 A=pd.concat(R,ignore_index=True);B=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);C=pd.DataFrame(CAL)
 assert (A.cash>=-1e-6).all() and (A.error<1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("proxy_calibration",C)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),exact_477_primary_passive_lagged_rows=exact,calibration=len(C),older_daily_proxy_only=True,vintage_sha_old=sha(oldfile),vintage_sha_new=sha(newfile),maxerr=float(A.error.max()));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&(S.slip==.0015)&(S.window=="all")].round(4).to_string(index=False));print(K[(K.capital==50000)&(K.slip==.0015)&(K.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
