"""Study481: adaptive conditional sign mapping with matured past broad ETF returns."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("adaptive","relative_only","state_blind","m2","lagged","complement","local","passive")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def adaptive(E,adj):
 e=E.copy().reset_index(drop=True);q=np.log(adj[["510300","510500"]]).mean(axis=1).reindex(e.signal_date).to_numpy();assert np.isfinite(q).all()
 states=e.condition.to_numpy(bool);rows=[]
 for i in range(len(e)):
  # Label k matures at signal k+1; current close known, trades only next day.
  k=np.arange(max(0,i-24),i);ret=q[k+1]-q[k];st=states[k]
  vals={};n={};se={}
  for v in (False,True):
   a=ret[st==v];n[v]=len(a);vals[v]=float(a.mean()) if len(a) else np.nan;se[v]=float(a.std(ddof=1)/np.sqrt(len(a))) if len(a)>1 else np.nan
  full=(len(k)==24 and min(n.values())>=6);bad=-1;relative=True;active=True;blind=True
  if len(k)==24:
   blind=not(float(ret.mean()+ret.std(ddof=1)/np.sqrt(len(ret)))<0)
  if full:
   low=min(vals,key=vals.get);high=not low;diff=vals[high]-vals[low];hurdle=math.sqrt(se[low]**2+se[high]**2)+.004
   if diff>hurdle:
    relative=states[i]!=low
    if vals[low]+se[low]<0:active=relative;bad=int(low)
  j=int(e["index"].iloc[i]);local=bool(j>=60 and (np.log(adj[["510300","510500"]].iloc[j]/adj[["510300","510500"]].iloc[j-60]).mean()>0))
  rows.append(dict(adaptive=bool(active),relative_only=bool(relative),state_blind=bool(blind),m2=bool(states[i]),lagged=bool(e.previous.iloc[i]),complement=bool(not states[i]),local=local,passive=True,score0=vals[False],score1=vals[True],se0=se[False],se1=se[True],n0=n[False],n1=n[True],selected_bad=bad,qualified=bool(full),matured_count=len(k),latest_label_maturity=e.signal_date.iloc[i] if len(k) else ""))
 return pd.concat([e,pd.DataFrame(rows)],axis=1)
def W(index,E,code,p):
 valid=np.arange(len(index))>=int(E["index"].iloc[0]);t=pd.Series("",index=index);state=pd.Series("warmup",index=index);t.loc[E.signal_date]=np.where(E[p],code,"");state.loc[E.signal_date]=E.state.to_numpy();assert np.array_equal(t.loc[E.signal_date].ne(""),E[p])
 return pd.DataFrame(dict(state=state,state_target=t,valid=valid),index=index)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py")
 V0=pd.read_csv(r/"dot_v2_pboc_money_older_vintage_20270102"/"monthly_vintages_final.csv");V1=pd.read_csv(r/"dot_v2_pboc_money_vintage_20270102"/"monthly_vintages.csv")
 data0,adj0,ac0,_=old.prepare(r,r/"dot_v2_older_independent_source_20270102");adj0=adj0.loc[adj0.index<="2019-12-31"]
 cl,adj,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;ac1["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 # repaired engine needs global sha
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 prior=pd.read_csv(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"daily.csv",dtype={"code":str})
 prior=prior[prior.source.isin(["old_proxy","recent_actual"])&prior.policy.isin(["m2","passive","lagged","complement"])]
 R=[];B=[];S=[];K=[];D=[];exact=0
 for source,index,V,A,data,ac in [("old_proxy",adj0.index,V0,adj0,data0,ac0),("recent_actual",cl.index,V1,adj,None,ac1)]:
  for off in (0,5):
   E=base.schedule(index,V,off);Q=set(E["index"]);F=adaptive(E,A);cut=30
   pd.testing.assert_frame_equal(F.iloc[:cut],adaptive(E.iloc[:cut],A),check_dtype=False)
   mut=A.copy();mut.iloc[int(E["index"].iloc[cut]):]*=5;pd.testing.assert_frame_equal(F.iloc[:cut],adaptive(E,mut).iloc[:cut],check_dtype=False)
   F["source"]=source;F["offset"]=off;D.append(F)
   for code in CODES:
    for cap in (30000,50000):
     for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
      paths={}
      for p in POLICIES:
       sig=W(index,F,code,p)
       if source=="recent_actual":v,b=execute(cl,sig,bars,ac,q,cap,True,schedule=Q)
       else:v,b=base.simulate(data[code],sig,ac[code],code,cap,Q,slip)
       if p in ("m2","passive","lagged","complement"):
        oldv=prior[(prior.source==source)&(prior.offset==off)&(prior.code==code)&(prior.capital==cap)&(prior.slip==slip)&(prior.policy==p)].reset_index(drop=True)
        cols=["date","nav","ret","qty","cash","gross_turn","fees"];pd.testing.assert_frame_equal(v[cols],oldv[cols],check_dtype=False,check_exact=False,atol=1e-9,rtol=1e-10);exact+=len(v)
       key=dict(source=source,offset=off,code=code,capital=cap,slip=slip,policy=p);paths[p]=v.set_index("date").ret
       for k,val in key.items():v[k]=val;b[k]=val
       R.append(v);B.append(b)
       for window,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        yy=v if start is None else v[v.date>=start];S.append(dict(**key,window=window,**base.stats(yy,cap)))
      for p in POLICIES[1:]:
       aa=paths["adaptive"];bb=paths[p];assert aa.index.equals(bb.index)
       for window,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        mask=np.ones(len(aa),bool) if start is None else aa.index>=start;K.append(dict(source=source,offset=off,code=code,capital=cap,slip=slip,window=window,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);B=pd.concat(B,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for n,v in [("daily",R),("orders",B),("summary",S),("paired",K),("adaptive_decisions",D)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(B),maxerr=float(R.error.max()),exact_480_baseline_rows=exact,prefix_and_mutation=True,older_proxy_only=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(D.groupby(["source","offset"])[["qualified","adaptive","relative_only","state_blind"]].sum());print(S[(S.capital==50000)&(S.slip==.0015)&(S.window=="all")].round(4).to_string(index=False));print(K[(K.capital==50000)&(K.slip==.0015)&(K.window=="all")].round(4).to_string(index=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if __name__=="__main__":main()
