"""Study518: lagged IPO supply pressure relative to A-share secondary turnover."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
P=("absorb","amount_only","turnover_only","momentum","inverse","lagged","passive300","passive500","equal")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def create(A,V):
 v=V.copy().sort_values("month").set_index("month");assert v.index.is_unique
 ipo=v.ipo_total.rolling(3).sum();turn=v.a_turnover.rolling(3).sum();ratio=ipo/turn
 p0=ratio.shift(1).rolling(12,min_periods=10).median();p1=ipo.shift(1).rolling(12,min_periods=10).median();p2=turn.shift(1).rolling(12,min_periods=10).median()
 D=pd.DataFrame(dict(pressure=ratio-p0,amount=ipo-p1,turnover=turn-p2),index=v.index);D["valid"]=D.notna().all(axis=1)
 return D[(D.index>=A.index[0][:7])&(D.index<=A.index[-1][:7])]
def schedule(A,F,off):
 R=[];idx=A.index;cur={p:"510300" for p in P if p not in ("passive300","passive500","equal","lagged")};cur["inverse"]="510500";previous="510300"
 for month,row in F.iterrows():
  known=str((pd.Period(month,freq="M")+1).end_time.date())
  j=idx.searchsorted(known,side="right")+off
  if j>=len(idx)-1:continue
  assert idx[j]>known;state="unknown_hold"
  if row.valid:
   if row.pressure>0:cur["absorb"]="510300";cur["inverse"]="510500";state="high_supply_pressure"
   elif row.pressure<0:cur["absorb"]="510500";cur["inverse"]="510300";state="low_supply_pressure"
   else:state="ambiguous_hold"
   if row.amount>0:cur["amount_only"]="510300"
   elif row.amount<0:cur["amount_only"]="510500"
   if row.turnover<0:cur["turnover_only"]="510300"
   elif row.turnover>0:cur["turnover_only"]="510500"
  if j>=60:cur["momentum"]=A[list(CODES)].pct_change(60).iloc[j].idxmax()
  d=dict(index=int(j),source_date=month,available_date=known,date=idx[j],state=state,valid_source=bool(row.valid),**cur,lagged=previous,passive300="510300",passive500="510500")
  previous=cur["absorb"];R.append(d)
 E=pd.DataFrame(R);assert E["index"].is_unique and E["index"].is_monotonic_increasing
 return E
def plan(A,E,p):
 idx=A.index;valid=np.arange(len(idx))>=E["index"].iloc[0];t=pd.Series("",index=idx);s=pd.Series("warmup",index=idx);t.loc[E.date]=E[p].to_numpy();s.loc[E.date]=E.state.to_numpy()
 return pd.DataFrame(dict(state=s,state_target=t,valid=valid),index=idx)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_sse_ipo_monthly_supply_source_20270102"/"monthly_ipo.csv";src2=r/"dot_v2_sse_monthly_a_turnover_source_20270102"/"monthly_turnover.csv";V=pd.read_csv(src).merge(pd.read_csv(src2)[["month","a_turnover"]],on="month",validate="one_to_one");assert len(V)==167
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");older=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py")
 data0,A0,ac0,audit=older.prepare(r,r/"dot_v2_older_independent_source_20270102");A0=A0.loc[A0.index<="2019-12-31"];audit.to_csv(o/"older_source_audit.csv",index=False)
 cl,A1,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 eng=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(eng,"monthly_execution","exec"),dict(np=np,pd=pd,math=math,GRID=x.GRID),globals())
 eng2=inspect.getsource(style.proxy).replace("cap,slip):","cap,slip,schedule):").replace("if (i-first-1)%STEP==0:","if (i-1) in schedule:");exec(compile(eng2,"monthly_proxy_execution","exec"),dict(np=np,pd=pd,math=math,CODES=CODES),globals())
 R=[];O=[];S=[];K=[];D=[];CAL=[];actual={};exact=0
 for source,A,data,ac in [("old_proxy",A0,data0,ac0),("recent_actual",A1,None,ac1),("recent_proxy",A1,data1,ac1)]:
  F=create(A,V);cut=F.index[24];t=V.copy();t.loc[t.month>cut,["ipo_total","a_turnover"]]*=100;pd.testing.assert_frame_equal(F.loc[:cut],create(A,t).loc[:cut])
  for off in range(5):
   E=schedule(A,F,off);c=F.index[24];Ea=schedule(A,F.loc[:c],off);pd.testing.assert_frame_equal(E[E.source_date<=c].reset_index(drop=True),Ea.reset_index(drop=True))
   E["source"]=source;E["offset"]=off;D.append(E);Q=set(E["index"]);W={p:plan(A,E,p) for p in P if p!="equal"}
   for cap in (30000,50000):
    for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
     paths={}
     def run(w,c):return execute(cl,w,bars,ac,q,c,True,schedule=Q) if data is None else proxy(data,w,ac,c,slip,Q)
     for p in P:
      if p=="equal":
       a,b=run(W["passive300"],cap//2);c,d=run(W["passive500"],cap-cap//2);u=style.equal(a,c,cap);b=pd.concat([b,d],ignore_index=True)
      else:u,b=run(W[p],cap)
      if data is not None and p in ("passive300","passive500"):
       code="510300" if p=="passive300" else "510500";a0,_=base.simulate(data[code],W[p],ac[code],code,cap,Q,slip);cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
      key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p);paths[p]=u.set_index("date").ret
      for k,v in key.items():u[k]=v;b[k]=v
      R.append(u);O.append(b)
      for win,mask in [("all",np.ones(len(u),bool)),("early",u.date<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",u.date>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:
       a=u[mask];S.append(dict(**key,window=win,**base.stats(a,cap),turnover=a.gross_turn.sum()/cap))
      key0=(off,cap,p)
      if source=="recent_actual":actual[key0]=paths[p]
      if source=="recent_proxy":
       a=actual[key0];assert a.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+a)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=a.corr(paths[p])))
     for p in P[1:]:
      aa=paths["absorb"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",aa.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["source","capital","slip","window","policy"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["source","capital","slip","window","control"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T),("proxy_calibration",CAL)]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,exact_fixed_proxy_rows=exact,source_sha=sha(src),turnover_source_sha=sha(src2),old_proxy_not_actual=True,publication_one_full_month_lag=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()


