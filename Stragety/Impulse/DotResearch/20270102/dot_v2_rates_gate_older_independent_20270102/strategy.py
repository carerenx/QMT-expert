"""Study455: disjoint earlier Treasury-only defensive gate, daily proxy only.
Frozen all 20 clocks, no phase selection; 2020+ opening-proxy calibration against actual 453/454."""
import argparse,hashlib,importlib.util,json,math
from pathlib import Path
import numpy as np,pandas as pd
CODES=("510050","510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICY=("rates","passive","lagged")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def older_us(r,o,x):
 p=[o/"dgs2_older.csv",o/"dgs10_older.csv",r/"dot_v2_us_yield_curve_state_20270102"/"treasury_archive.csv"]
 s=x.fred(p[0],"DGS2");l=x.fred(p[1],"DGS10");a=pd.read_csv(p[2]);a.index=pd.to_datetime(a.Date,format="%m/%d/%y");a=a.sort_index()
 v=pd.concat([s,l,pd.to_numeric(a["2 Yr"],errors="coerce"),pd.to_numeric(a["10 Yr"],errors="coerce")],axis=1).loc["2014-01-01":"2020-01-03"];v.columns=["short","long","a2","a10"]
 both=v.notna().all(axis=1);ok=both&(abs(v.short-v.a2)<=.0051)&(abs(v.long-v.a10)<=.0051);assert ok.sum()==both.sum()
 v=v.loc[ok].copy();dy=v.short.diff(20);ds=(v.long-v.short).diff(20)
 state=np.where(dy<0,np.where(ds>0,"bull_steepen",np.where(ds<0,"bull_flatten","neutral")),np.where(dy>0,np.where(ds<0,"bear_flatten",np.where(ds>0,"bear_steepen","neutral")),"neutral"))
 state=np.where(dy.notna()&ds.notna(),state,"unknown");known=(v.index[1:]+pd.Timedelta(hours=19)).tz_localize("America/New_York").tz_convert("Asia/Shanghai")
 return pd.DataFrame(dict(state=state[:-1],us_date=v.index[:-1].strftime("%Y-%m-%d")),index=known),dict(sessions=len(v),archive_pairs=int(ok.sum()),source_sha={f.name:sha(f) for f in p})
def sig(F,code,off,po):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=np.arange(len(F))>=first
 active=valid&F.valid.to_numpy()&F.state.ne("bear_flatten").to_numpy()
 if po=="passive":active=valid
 elif po=="lagged":
  old=active.copy();active=np.r_[np.zeros(20,bool),old[:-20]];active[:first+20]=old[:first+20]
 return first,active
def simulate(p,F,ac,code,cap,off,po,slip):
 first,active=sig(F,code,off,po);dates=F.index.tolist();p=p.loc[dates];op=p.open.to_numpy(float);cl=p.close.to_numpy(float);vol=p.volume.to_numpy(float);cash=float(cap);qty=0;due={};last=float(cap);target=False;signal="";nav=[];rets=[];activeqty=[];cashs=[];errs=[];orders=[];turn=[]
 for i in range(first+1,len(dates)):
  dt=dates[i]
  if qty and dt in ac:
   div,split,pay=ac[dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  if (i-first-1)%20==0:target=bool(active[i-1]);signal=dates[i-1]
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
    orders.append(dict(date=dt,signal_date=signal,qty=n,side=side,open_proxy=op[i],modeled_price=price,fee=fee,cash=cash))
  err=max(abs(cash-(c0-side*n*price-fee)),abs(qty-(q0+side*n)));assert err<1e-6 and cash>=-1e-6 and qty>=0
  v=cash+sum(due.values())+qty*cl[i];assert v>0
  nav.append(v);rets.append(v/last-1);activeqty.append(qty);cashs.append(cash);turn.append(n*price);errs.append(err);last=v
 return pd.DataFrame(dict(date=dates[first+1:],nav=nav,ret=rets,qty=activeqty,cash=cashs,error=errs,gross_turn=turn)),pd.DataFrame(orders)
def stats(v):
 nav=np.cumprod(1+v.ret.to_numpy());return dict(net=nav[-1]-1,dd=float(np.min(nav/np.maximum.accumulate(np.r_[1.,nav])[1:]-1)),days=len(v),active=float((v.qty>0).mean()))
def pair(a,b):
 d=np.log1p(a)-np.log1p(b);v=d.groupby(d.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];z=v[ix].sum(1)
 return dict(log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(z,.025),hi=np.quantile(z,.975),months=n)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");y=module(r/"dot_v2_us_yield_curve_state_20270102"/"strategy.py");old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 data0,adj0,ac0,audit=old.prepare(r,r/"dot_v2_older_independent_source_20270102");audit.to_csv(o/"older_source_audit.csv",index=False)
 adj0=adj0.loc[adj0.index<="2019-12-31"];us0,proof0=older_us(r,o,x);F0=x.features(adj0,us0)
 # 2019 rate source overlap independently crosschecked where 452 warmup is known.
 us1,_=y.risk_source(r,r/"dot_v2_us_yield_curve_state_20270102",x);comp=us0.merge(us1,on="us_date",suffixes=("_old","_new"));comp=comp[comp.state_new!="unknown"];assert (comp.state_old==comp.state_new).all()
 cl,adj,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q)
 c,z,ac,qual,au=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;ac1["159915"]=ac;q["159915"]=qual
 import inspect
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("510050","159915"):').replace('["sh"+c]', '[( "sz" if c.startswith("15") else "sh")+c]')
 exec(compile(repair,"fixed_source_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 F1=x.features(adj,us1);assert F1.state.tolist()==pd.read_csv(r/"dot_v2_us_yield_curve_state_20270102"/"state_calendar.csv").state.tolist()
 data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 actual1=pd.read_csv(r/"dot_v2_yield_gate_all_phase_20270102"/"daily.csv",dtype={"code":str});actual2=pd.read_csv(r/"dot_v2_rates_gate_cross_instrument_20270102"/"daily.csv",dtype={"code":str})
 real=pd.concat([actual1[actual1.policy.isin(["rates_only","passive","lagged"])].assign(policy=lambda z:z.policy.replace("rates_only","rates")),actual2[actual2.policy.isin(["rates","passive","lagged"])]])
 del actual1,actual2
 R=[];O=[];S=[];K=[];CAL=[];D=[]
 for period,F,data,acts in [("old_2015_19",F0,data0,ac0),("recent_proxy_2020_26",F1,data1,ac1)]:
  cuts=[("all",None),("2017_19","2017-01-01")] if period.startswith("old") else [("all",None),("2024+","2024-01-01")]
  for off in range(20):
   for code in CODES:
    for cap in ((30000,50000) if period.startswith("old") else (50000,)):
     for slip in ((.0015,.003) if period.startswith("old") else (.0015,)):
      v={}
      for po in POLICY:
       y,b=simulate(data[code],F,acts[code],code,cap,off,po,slip);key=dict(period=period,offset=off,code=code,capital=cap,slip=slip,policy=po);v[po]=y.set_index("date").ret
       for n,k in key.items():y[n]=k;b[n]=k
       R.append(y);O.append(b)
       for window,cut in cuts:
        yy=y if cut is None else y[y.date>=cut];S.append(dict(**key,window=window,**stats(yy)))
       if period.startswith("recent"):
        rr=real[(real.offset==off)&(real.code==code)&(real.capital==cap)&(real.policy==po)].set_index("date").ret
        assert rr.index.equals(v[po].index),(code,off,po,len(rr),len(v[po]))
        CAL.append(dict(**key,actual_net=np.prod(1+rr)-1,proxy_net=np.prod(1+v[po])-1,day_corr=rr.corr(v[po]),log_error=float(np.log1p(v[po]).sum()-np.log1p(rr).sum())))
      for po in ("passive","lagged"):
       for window,cut in cuts:
        mask=np.ones(len(v["rates"]),bool) if cut is None else v["rates"].index>=cut
        K.append(dict(period=period,offset=off,code=code,capital=cap,slip=slip,window=window,control=po,**pair(v["rates"][mask],v[po][mask])))
 A=pd.concat(R,ignore_index=True);B=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);C=pd.DataFrame(CAL);T=[]
 assert (A.cash>=-1e-6).all() and (A.error<1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for key,z in S.groupby(["period","code","capital","slip","window","policy"]):T.append(dict(kind="absolute",period=key[0],code=key[1],capital=key[2],slip=key[3],window=key[4],policy=key[5],median=z.net.median(),worst=z.net.min(),best=z.net.max(),positive=int((z.net>0).sum()),median_dd=z.dd.median()))
 for key,z in K.groupby(["period","code","capital","slip","window","control"]):T.append(dict(kind="relative",period=key[0],code=key[1],capital=key[2],slip=key[3],window=key[4],policy=key[5],median=z.log_alpha.median(),worst=z.log_alpha.min(),best=z.log_alpha.max(),positive=int((z.log_alpha>0).sum()),ci_positive=int((z.lo>0).sum()),trim_positive=int((z.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,z in [("daily",A),("orders",B),("summary",S),("paired",K),("phase_summary",T),("proxy_calibration",C)]:z.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),maxerr=float(A.error.max()),older_rate_source=proof0,overlap_2019=len(comp),older_not_actual_minute=True,all20_phases=True,actual_calibration=len(C));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

