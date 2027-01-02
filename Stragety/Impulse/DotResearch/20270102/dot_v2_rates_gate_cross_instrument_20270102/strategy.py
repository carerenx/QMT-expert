
"""Study 454: unchanged pure Treasury bear-flattening cash gate transfer to
new broad large and growth ETF instruments, all 20 clocks, no phase selection."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
CODES=("510050","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("rates","passive","lagged","local_only")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def plans(F,code,offset,policy):
 start=int(np.flatnonzero(F.valid)[0])+offset;valid=pd.Series(True,index=F.index);valid.iloc[:start]=False
 active=valid&F.valid&F.state.ne("bear_flatten")
 if policy=="passive":active=valid
 elif policy=="local_only":active=valid&F.local_trend
 elif policy=="lagged":
  old=active.copy();active=old.shift(20,fill_value=False);active.iloc[:start+20]=old.iloc[:start+20]
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index)
def pair(p,q):
 d=np.log1p(p)-np.log1p(q);v=d.groupby(d.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];a=v[ix].sum(1)
 return dict(log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(a,.025),hi=np.quantile(a,.975))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");y=module(r/"dot_v2_us_yield_curve_state_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,audit=m.load(r);c,z,ac,qual,au=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;acts["159915"]=ac;q["159915"]=qual;audit.append(au);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
 # Identical strict source extension as 448, with exchange prefix made explicit for new SZ code.
 import inspect
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("510050","159915"):').replace('["sh"+c]', '[( "sz" if c.startswith("15") else "sh")+c]')
 exec(compile(repair,"fixed_source_repair","exec"),globals());meta=repair_sources(r,o,cl,bars,q)
 us,_=y.risk_source(r,r/"dot_v2_us_yield_curve_state_20270102",x);F=x.features(adj,us)
 assert F.state.tolist()==pd.read_csv(r/"dot_v2_us_yield_curve_state_20270102"/"state_calendar.csv").state.tolist()
 R=[];O=[];S=[];K=[];D=[]
 # Direct rates-only vs passive in original ETFs from frozen 453, no recomputation or phase selection.
 prior=pd.read_csv(r/"dot_v2_yield_gate_all_phase_20270102"/"daily.csv")
 for key,g in prior[prior.policy.isin(["rates_only","passive","combined","lagged"])].groupby(["offset","code","capital"]):
  q0=g[g.policy=="rates_only"].set_index("date").ret
  for p in ("passive","combined","lagged"):
   p0=g[g.policy==p].set_index("date").ret
   for period,mask in [("all",np.ones(len(q0),bool)),("pre2024",q0.index<"2024-01-01"),("2024+",q0.index>="2024-01-01"),("2026",q0.index>="2026-01-01")]:
    K.append(dict(offset=key[0],code=str(key[1]),capital=key[2],period=period,control=p,source="previous_453",**pair(q0[mask],p0[mask])))
 for off in range(20):
  for code in CODES:
   W={p:plans(F,code,off,p) for p in POLICIES};first=int(np.flatnonzero(W["rates"].valid)[0]);cut=1000
   for p in POLICIES:pd.testing.assert_frame_equal(W[p].iloc[:cut],plans(F.iloc[:cut],code,off,p))
   for j in range(first,len(F)-1,20):D.append(dict(offset=off,code=code,signal_date=F.index[j],state=F.state.iloc[j],**{p:W[p].state_target.iloc[j] for p in POLICIES}))
   for cap in (30000,50000):
    vals={}
    for p in POLICIES:
     v,b=x.execute(cl,W[p],bars,acts,q,cap,True,step=20);key=dict(offset=off,code=code,capital=cap,policy=p);vals[p]=v.set_index("date").ret
     for n,k in key.items():v[n]=k;b[n]=k
     R.append(v);O.append(b)
     for period,z in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(z),turnover=z.gross_turn.sum()/cap,fees=z.fees.sum()/cap,active=(z.qty>0).mean()))
    q0=vals["rates"]
    for p in POLICIES[1:]:
     v0=vals[p]
     for period,mask in [("all",np.ones(len(q0),bool)),("pre2024",q0.index<"2024-01-01"),("2024+",q0.index>="2024-01-01"),("2026",q0.index>="2026-01-01")]:
      K.append(dict(offset=off,code=code,capital=cap,period=period,control=p,source="new_instrument",**pair(q0[mask],v0[mask])))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);T=[]
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for key,z in S.groupby(["code","capital","period","policy"]):T.append(dict(kind="absolute",code=key[0],capital=key[1],period=key[2],policy=key[3],median=z.net.median(),worst=z.net.min(),best=z.net.max(),positive=int((z.net>0).sum()),median_dd=z.dd.median()))
 for key,z in K.groupby(["code","capital","period","control"]):T.append(dict(kind="relative",code=key[0],capital=key[1],period=key[2],policy=key[3],median=z.log_alpha.median(),worst=z.log_alpha.min(),best=z.log_alpha.max(),positive=int((z.log_alpha>0).sum()),ci_positive=int((z.lo>0).sum()),trim_positive=int((z.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("phase_summary",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),maxerr=float(A.error.max()),source_calendar_exact=True,old453_daily_sha=sha(r/"dot_v2_yield_gate_all_phase_20270102"/"daily.csv"),prefix=True,all20_phases=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&T.period.isin(["all","2024+","2026"])].round(4).to_string(index=False))
if __name__=="__main__":main()

