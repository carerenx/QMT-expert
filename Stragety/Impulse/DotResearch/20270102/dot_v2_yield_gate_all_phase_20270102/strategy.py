
"""Study 453: all 20 decision phases for unchanged Treasury risk-off gate.
No selection of a best phase; true historical execution and matched baselines."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd
CODES=("510300","510500")
POLICIES=("combined","passive","rates_only","local_only","lagged")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def plan(adj,F,y,code,policy,offset):
 original=y.plan(adj,F,"same300" if code=="510300" else "same500",offset)
 if policy=="combined":return original
 v=original.copy();valid=v.valid
 if policy=="passive":v.loc[valid,"state_target"]=code
 elif policy=="rates_only":v["state_target"]=np.where(valid&F.valid&F.state.ne("bear_flatten"),code,"")
 elif policy=="local_only":v["state_target"]=np.where(valid&F.local_trend,code,"")
 elif policy=="lagged":
  first=int(np.flatnonzero(valid)[0]);v["state_target"]=original.state_target.shift(20).fillna("");v.iloc[:first+20,v.columns.get_loc("state_target")]=original.state_target.iloc[:first+20]
 else:raise ValueError(policy)
 return v
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_us_yield_curve_state_20270102"
 y=module(src/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q)
 us,_=y.risk_source(r,src,x);F=x.features(adj,us);orig=pd.read_csv(src/"daily.csv",dtype={"target":str,"pos":str}).fillna({"target":"","pos":""});oldF=pd.read_csv(src/"state_calendar.csv");assert F.state.tolist()==oldF.state.tolist()
 R=[];O=[];S=[];K=[];D=[];exact=0
 for off in range(20):
  for code in CODES:
   W={p:plan(adj,F,y,code,p,off) for p in POLICIES};first=int(np.flatnonzero(W["combined"].valid)[0]);cut=1000
   for p in POLICIES:pd.testing.assert_frame_equal(W[p].iloc[:cut],plan(adj.iloc[:cut],F.iloc[:cut],y,code,p,off))
   for i in range(first,len(adj)-1,20):D.append(dict(offset=off,code=code,signal_date=adj.index[i],state=F.state.iloc[i],us_date=F.us_date.iloc[i],**{p:W[p].state_target.iloc[i] for p in POLICIES}))
   for cap in (30000,50000):
    vals={}
    for p in POLICIES:
     v,b=x.execute(cl,W[p],bars,acts,q,cap,True,step=20);key=dict(offset=off,code=code,capital=cap,pressure=True,policy=p);vals[p]=v.set_index("date").ret
     if off in (0,10) and p in ("combined","passive"):
      ctrl=("same" if p=="combined" else "passive")+code[-3:];z=orig[(orig.offset==off)&(orig.capital==cap)&orig.pressure&(orig.policy==ctrl)]
      cols=["date","signal_date","state","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"]
      pd.testing.assert_frame_equal(v[cols].reset_index(drop=True),z[cols].reset_index(drop=True),check_exact=False,rtol=1e-10,atol=1e-10);exact+=len(v)
     for n,k in key.items():v[n]=k;b[n]=k
     R.append(v);O.append(b)
     for period,z in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(z),active=(z.qty>0).mean(),fees=z.fees.sum()/cap,turnover=z.gross_turn.sum()/cap))
    for p in POLICIES[1:]:
     diff=np.log1p(vals["combined"])-np.log1p(vals[p])
     for period,z in [("all",diff),("pre2024",diff[diff.index<"2024-01-01"]),("2024+",diff[diff.index>="2024-01-01"]),("2026",diff[diff.index>="2026-01-01"])]:
      v=z.groupby(z.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];a0=v[ix].sum(1)
      K.append(dict(offset=off,code=code,capital=cap,pressure=True,period=period,control=p,months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(a0,.025),hi=np.quantile(a0,.975)))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);T=[]
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for key,z in S.groupby(["code","capital","period","policy"]):
  assert len(z)==20;T.append(dict(kind="absolute",code=key[0],capital=key[1],period=key[2],policy=key[3],phases=20,median=z.net.median(),worst=z.net.min(),best=z.net.max(),positive=int((z.net>0).sum()),median_dd=z.dd.median(),worst_dd=z.dd.min()))
 for key,z in K.groupby(["code","capital","period","control"]):
  assert len(z)==20;T.append(dict(kind="relative",code=key[0],capital=key[1],period=key[2],policy=key[3],phases=20,median=z.log_alpha.median(),worst=z.log_alpha.min(),best=z.log_alpha.max(),positive=int((z.log_alpha>0).sum()),ci_positive=int((z.lo>0).sum()),trim_positive=int((z.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("phase_summary",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),days=len(A),fills=len(B),exact_old_rows=exact,phases=20,decisions=len(D),source_calendar_exact=True,maxerr=float(A.error.max()),prefix=True,phase_not_independent=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&T.period.isin(["all","2024+","2026"])].round(4).to_string(index=False))
if __name__=="__main__":main()

