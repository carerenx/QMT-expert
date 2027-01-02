"""Study472: exact year/month exposure and switch-matched retrospective diagnostic for PPI contrarian."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,itertools,math
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
CODES=("510300","510500","159915")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def match(E,index,adj,mode,seed=20270102):
 E=E.copy();idx=E["index"].to_numpy();length=np.diff(np.r_[idx,len(index)-1]);a=E.condition.to_numpy(bool);trend=np.array([j>=60 and np.log(adj[["510300","510500"]].iloc[j]/adj[["510300","510500"]].iloc[j-60]).mean()>0 for j in idx]);yr=E.signal_date.str[:4].to_numpy()
 groups=[];audit=[]
 for y in sorted(set(yr)):
  j=np.flatnonzero(yr==y);v=a[j];L=length[j];tr=trend[j];options=[]
  for b in itertools.product((False,True),repeat=len(j)):
   b=np.asarray(b,bool)
   if b[0]!=v[0] or b[-1]!=v[-1] or b.sum()!=v.sum() or (b[1:]!=b[:-1]).sum()!=(v[1:]!=v[:-1]).sum():continue
   if np.dot(b.astype(int),L)!=np.dot(v.astype(int),L):continue
   if mode=="year_trend" and int((b&tr).sum())!=int((v&tr).sum()):continue
   options.append(b)
  assert options;groups.append((j,options));audit.append(dict(mode=mode,year=y,decisions=len(j),active_months=int(v.sum()),active_days=int(np.dot(v.astype(int),L)),switches=int((v[1:]!=v[:-1]).sum()),positive_trend_active=int((v&tr).sum()),alternatives=len(options)-1))
 rng=np.random.default_rng(seed);paths=[];seen={tuple(a)}
 # Sample uniformly by year, exclude identity and duplicates. Exhaustive if small support.
 count=int(np.prod([len(v) for _,v in groups],dtype=object))
 if count<=50000:
  iterator=itertools.product(*(range(len(o)) for _,o in groups))
  combos=list(iterator);rng.shuffle(combos)
 else:combos=[tuple(rng.integers(len(o)) for _,o in groups) for _ in range(20000)]
 for choice in combos:
  b=a.copy()
  for (j,opts),k in zip(groups,choice):b[j]=opts[k]
  tu=tuple(b)
  if tu in seen:continue
  assert b.sum()==a.sum() and int(b@length)==int(a@length) and (b[1:]!=b[:-1]).sum()==(a[1:]!=a[:-1]).sum()
  seen.add(tu);paths.append(b)
  if len(paths)>=16:break
 return paths,pd.DataFrame(audit),length,trend,count
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py");s=module(r/"dot_v2_ppi_contrarian_independent_20270102"/"strategy.py")
 V0=pd.read_csv(r/"dot_v2_nbs_ppi_older_vintage_20270102"/"monthly_vintages.csv");V1=pd.read_csv(r/"dot_v2_nbs_cpi_ppi_vintage_20270102"/"monthly_vintages.csv")
 data0,adj0,ac0,_=old.prepare(r,r/"dot_v2_older_independent_source_20270102");adj0=adj0.loc[adj0.index<="2019-12-31"]
 cl,adj,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;ac1["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 prior=pd.read_csv(r/"dot_v2_ppi_contrarian_independent_20270102"/"daily.csv",dtype={"code":str})
 prior=prior[(prior.capital==50000)&(prior.slip==.0015)&(prior.policy=="contrarian")]
 R=[];B=[];A=[];D=[];P=[];K=[];T=[];supports=[]
 for source,index,ad,V,data,ac in [("old_proxy",adj0.index,adj0,V0,data0,ac0),("recent_actual",cl.index,adj,V1,None,ac1)]:
  for off in (0,5):
   E=s.schedule(index,V,off);Q=set(E["index"]);actual=E.condition.to_numpy(bool)
   for mode in ("year_exact","year_trend"):
    paths,audit,L,trend,count=match(E,index,ad,mode);audit["source"]=source;audit["offset"]=off;A.append(audit);supports.append(dict(source=source,offset=off,mode=mode,combinations=count,distinct_controls=len(paths)))
    for j,b in enumerate(paths):
     E1=E.copy();E1.condition=b
     for i,v in enumerate(b):D.append(dict(source=source,offset=off,mode=mode,control=j,signal_date=E.signal_date.iloc[i],original=bool(actual[i]),placebo=bool(v),duration=int(L[i]),local_trend=bool(trend[i])))
     for code in CODES:
      W=s.plan(index,E1,"contrarian",code)
      if source=="recent_actual":v,orders=execute(cl,W,bars,ac,q,50000,True,schedule=Q)
      else:v,orders=s.simulate(data[code],W,ac[code],code,50000,Q,.0015)
      key=dict(source=source,offset=off,mode=mode,control=j,code=code)
      a0=prior[(prior.source==source)&(prior.offset==off)&(prior.code==code)].set_index("date");v0=v.set_index("date");assert a0.index.equals(v0.index)
      for k,av in key.items():v[k]=av;orders[k]=av
      R.append(v);B.append(orders)
      for window,mask in [("all",np.ones(len(a0),bool)),("later",a0.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:
       aa=a0.ret[mask];bb=v0.ret[mask];K.append(dict(**key,window=window,actual_net=np.prod(1+aa)-1,placebo_net=np.prod(1+bb)-1,actual_active=(a0.qty[mask]>0).mean(),placebo_active=(v0.qty[mask]>0).mean(),**z.pair(aa,bb)))
 if not R:raise ValueError("no nonidentity matched paths")
 R=pd.concat(R,ignore_index=True);B=pd.concat(B,ignore_index=True);A=pd.concat(A,ignore_index=True);D=pd.DataFrame(D);K=pd.DataFrame(K);S=pd.DataFrame(supports)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (B.signal_date<B.date).all()
 for (src,off,mode,code,window),g in K.groupby(["source","offset","mode","code","window"]):
  T.append(dict(source=src,offset=off,mode=mode,code=code,window=window,controls=len(g),actual=g.actual_net.iloc[0],median_placebo=g.placebo_net.median(),median_relative=g.log_alpha.median(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum()),actual_active=g.actual_active.iloc[0],median_placebo_active=g.placebo_active.median()))
 T=pd.DataFrame(T)
 for n,v in [("daily",R),("orders",B),("year_support",A),("supports",S),("decision_placebos",D),("paired",K),("comparison",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(K)//2,days=len(R),fills=len(B),maxerr=float(R.error.max()),retrospective_noncausal=True,exact_planned_exposure_days_and_switches=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S.to_string(index=False));print(T[T.window=="all"].round(4).to_string(index=False))
if __name__=="__main__":main()
