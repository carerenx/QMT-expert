"""Study477: prespecified M2 stable/rising comparator, strict lag, reserve and matched exposure."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
CODES=("510300","510500","159915")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def W(index,E,code,b):
 valid=np.arange(len(index))>=int(E["index"].iloc[0]);t=pd.Series("",index=index);state=pd.Series("warmup",index=index);t.loc[E.signal_date]=np.where(b,code,"");state.loc[E.signal_date]=E.state.to_numpy();assert np.array_equal(t.loc[E.signal_date].ne(""),b)
 return pd.DataFrame(dict(state=state,state_target=t,valid=valid),index=index)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");match=module(r/"dot_v2_ppi_contrarian_matched_20270102"/"strategy.py");p0=module(r/"dot_v2_ppi_contrarian_independent_20270102"/"strategy.py")
 cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;acts["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 src=r/"dot_v2_pboc_money_activity_gate_20270102";D=pd.read_csv(src/"decision_calendar.csv");old=pd.read_csv(src/"daily.csv",dtype={"code":str,"target":str,"pos":str}).fillna({"target":"","pos":""});old=old[old.pressure&old.policy.isin(["m2_deceleration","passive"])]
 R=[];B=[];S=[];K=[];P=[];A=[];exact=0
 for off in (0,5):
  E=D[D.offset==off].copy().reset_index(drop=True);assert len(E)==83;Q=set(E["index"]);E["condition"]=E.active_m2_deceleration;cond=E.condition.to_numpy(bool);lag=np.r_[cond[0],cond[:-1]]
  supports={}
  for mode in ("year_exact","year_trend"):
   paths,audit,L,trend,count=match.match(E,cl.index,adj,mode);audit["offset"]=off;A.append(audit);supports[mode]=paths
   P.append(dict(offset=off,mode=mode,combinations=count,controls=len(paths)))
  for code in CODES:
   for cap in (30000,50000):
    v={}
    specs=[("m2",cond,cap),("passive",np.ones(len(E),bool),cap),("lagged",lag,cap),("reserve50",np.ones(len(E),bool),cap//2)]
    if cap==50000:
     for mode,paths in supports.items():
      for j,b0 in enumerate(paths):specs.append((mode+"_"+str(j),b0,cap))
    for po,b0,sub in specs:
     a,b=execute(cl,W(cl.index,E,code,b0),bars,acts,q,sub,True,schedule=Q)
     if po in ("m2","passive"):
      ctrl="m2_deceleration" if po=="m2" else "passive";a0=old[(old.offset==off)&(old.code==code)&(old.capital==cap)&(old.policy==ctrl)].reset_index(drop=True);cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(a[cols],a0[cols],check_dtype=False,check_exact=False,atol=1e-10,rtol=1e-10);exact+=len(a)
     a=p0.reserve(a,cap,sub);key=dict(offset=off,code=code,capital=cap,policy=po);v[po]=a.set_index("date").ret
     for k,val in key.items():a[k]=val;b[k]=val
     R.append(a);B.append(b)
     for period,g in [("all",a),("2024+",a[a.date>="2024-01-01"]),("2026",a[a.date>="2026-01-01"])]:S.append(dict(**key,period=period,**p0.stats(g,cap)))
    aa=v["m2"]
    for po,bb in v.items():
     if po=="m2":continue
     assert aa.index.equals(bb.index)
     for per,mask in [("all",np.ones(len(aa),bool)),("2024+",aa.index>="2024-01-01"),("2026",aa.index>="2026-01-01")]:
      K.append(dict(offset=off,code=code,capital=cap,period=per,control=po,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);B=pd.concat(B,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);A=pd.concat(A);P=pd.DataFrame(P)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (B.signal_date<B.date).all()
 T=[]
 K["family"]=K.control.str.replace(r"_(\d+)$","",regex=True)
 for (off,code,cap,per,fam),g in K.groupby(["offset","code","capital","period","family"]):
  T.append(dict(offset=off,code=code,capital=cap,period=per,control=fam,n=len(g),median_relative=g.log_alpha.median(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",R),("orders",B),("summary",S),("paired",K),("matched_summary",T),("support",P),("year_support",A)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=int(S[S.period=="all"].shape[0]),daily=len(R),fills=len(B),maxerr=float(R.error.max()),exact_475_rows=exact,matched_diagnostics_only=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(P.to_string(index=False));print(T[(T.capital==50000)&(T.period=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
