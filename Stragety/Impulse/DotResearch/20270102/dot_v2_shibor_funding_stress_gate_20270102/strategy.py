"""Study483: daily domestic funding stress with all clocks."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("confirmed_stress","inversion_only","rising_only","term_widening","lagged_stress","local_only","passive")
FIELDS=["cny","jpy","krw","twd","broad"]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def features(adj,V):
 v=V.copy().sort_values("date").set_index("date");assert v.index.is_unique
 v["on_minus_week"]=v.ON-v["1W"];v["inversion"]=v.on_minus_week.rolling(5).median()>0
 v["week5"]=v["1W"].rolling(5).mean();v["week20"]=v["1W"].rolling(20).mean();v["rising"]=v.week5>v.week20
 v["term"]=v["3M"]-v["1W"];v["term_widening"]=v.term.rolling(5).mean()>v.term.rolling(20).mean()
 v["valid"]=v.week20.notna()
 v["state"]=np.select([v.inversion&v.rising,v.inversion&~v.rising,~v.inversion&v.rising],["confirmed_funding_stress","transient_inversion","rising_without_inversion"],default="other")
 v.loc[~v.valid,"state"]="warmup"
 F=v.reindex(adj.index);assert F.valid.notna().all(), "every domestic equity trading date must have official fixing"
 F["local_trend"]=np.log(adj[["510300","510500"]]/adj[["510300","510500"]].shift(60)).mean(axis=1)>0
 return F
def plan(F,code,off,p,step):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=F.index);active=valid&F.valid&F.state.ne("confirmed_funding_stress")
 if p=="inversion_only":active=valid&F.valid&~F.inversion
 elif p=="rising_only":active=valid&F.valid&~F.rising
 elif p=="term_widening":active=valid&F.valid&~F.term_widening
 elif p=="lagged_stress":
  old=active.copy();active=old.shift(step,fill_value=False);active.iloc[:first+step]=old.iloc[:first+step]
 elif p=="local_only":active=valid&F.local_trend
 elif p=="passive":active=valid
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_shibor_official_daily_20270102"/"daily_shibor.csv";V=pd.read_csv(src);assert len(V)==3242
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_cross_instrument_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);(o/"base_source_recovery_proof.json").write_bytes((o/"source_recovery_proof.json").read_bytes())
 c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;acts["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"verified_growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 F=features(adj,V);cut=900;pd.testing.assert_frame_equal(F.iloc[:cut],features(adj.iloc[:cut],V));V2=V.copy();V2.loc[V2.date>=adj.index[cut],"ON"]=100;pd.testing.assert_frame_equal(F.iloc[:cut],features(adj.iloc[:cut],V2));F.to_csv(o/"state_calendar.csv",index_label="date")
 R=[];O=[];S=[];K=[];D=[];T=[]
 for step,off in [(st,j) for st in (5,20) for j in range(st)]:
  for code in CODES:
   W={p:plan(F,code,off,p,step) for p in POLICIES};first=int(np.flatnonzero(W["confirmed_stress"].valid)[0])
   for p in POLICIES:pd.testing.assert_frame_equal(W[p].iloc[:cut],plan(F.iloc[:cut],code,off,p,step))
   for i in range(first,len(F)-1,step):D.append(dict(step=step,offset=off,code=code,date=F.index[i],state=F.state.iloc[i],**{p:W[p].state_target.iloc[i] for p in POLICIES}))
   for cap in (30000,50000):
    vals={}
    for p in POLICIES:
     v,b=x.execute(cl,W[p],bars,acts,q,cap,True,step=step);key=dict(step=step,offset=off,code=code,capital=cap,policy=p);vals[p]=v.set_index("date").ret
     for k,j in key.items():v[k]=j;b[k]=j
     R.append(v);O.append(b)
     for period,g in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(g),fees=g.fees.sum()/cap,active=(g.qty>0).mean()))
    for p in POLICIES[1:]:
     aa=vals["confirmed_stress"];bb=vals[p];assert aa.index.equals(bb.index)
     for period,mask in [("all",np.ones(len(aa),bool)),("pre2024",aa.index<"2024-01-01"),("2024+",aa.index>="2024-01-01"),("2026",aa.index>="2026-01-01")]:
      K.append(dict(step=step,offset=off,code=code,capital=cap,period=period,control=p,**z.pair(aa[mask],bb[mask])))
 A=pd.concat(R,ignore_index=True);B=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D)
 assert len(R)==1050 and (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and A.error.max()<1e-6
 for (st,code,cap,per,p),g in S.groupby(["step","code","capital","period","policy"]):T.append(dict(kind="absolute",step=st,code=code,capital=cap,period=per,policy=p,median=g.net.median(),worst=g.net.min(),best=g.net.max(),median_dd=g.dd.median(),active=g.active.median()))
 for (st,code,cap,per,p),g in K.groupby(["step","code","capital","period","control"]):T.append(dict(kind="relative",step=st,code=code,capital=cap,period=per,policy=p,median=g.log_alpha.median(),worst=g.log_alpha.min(),best=g.log_alpha.max(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("phase_summary",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),states=F.state.value_counts().to_dict(),source_sha=sha(src),maxerr=float(A.error.max()),prefix_future_test=True,all5_and20_phases=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&T.period.isin(["all","2024+"])].round(4).to_string(index=False))
if __name__=="__main__":main()
