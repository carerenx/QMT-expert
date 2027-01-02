"""Study479: TSF real-economy loan and government credit composition."""
from pathlib import Path
import argparse,json,hashlib,importlib.util,inspect,math
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
CODES=("510300","510500","159915")
POLICIES=("fiscal_divergence","loan_falling","tsf_falling","gov_rising","gap_widening","lagged_divergence","local_only","passive")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def classify(V):
 v=V.copy().sort_values("month").reset_index(drop=True);assert v.month.tolist()==pd.period_range(v.month.iloc[0],v.month.iloc[-1],freq="M").astype(str).tolist()
 assert v[["loan_yoy","tsf_yoy","gov_yoy","corp_yoy"]].notna().all().all()
 v["release_date"]=v.available_date
 for k in ("loan","tsf","gov","corp"):v[k+"_delta"]=v[k+"_yoy"].diff().round(1)
 v.loc[v.month.eq("2023-01"),["loan_delta","tsf_delta","gov_delta","corp_delta"]]=np.nan
 v["loan_falling"]=v.loan_delta<0;v["gov_rising"]=v.gov_delta>0;v["tsf_falling"]=v.tsf_delta<0
 v["gov_loan_gap"]=(v.gov_yoy-v.loan_yoy).round(1);v["gap_widening"]=(v.gov_loan_gap.diff().round(1)>0)&v.loan_delta.notna()
 v["state"]=np.select([v.loan_falling&v.gov_rising,v.loan_falling&~v.gov_rising,~v.loan_falling&v.gov_rising],["fiscal_led_loan_slowing","broad_loan_slowing","joint_acceleration"],default="loan_stable_gov_not_rising")
 v.loc[v.loan_delta.isna(),"state"]="unknown_definition_transition"
 v["lag_state"]=v.state.shift(1);return v
def schedule(adj,V,offset):
 D=pd.Index(adj.index);out=[]
 for z in V.itertuples():
  if z.month<"2020-01":continue
  j=int(D.searchsorted(z.release_date,side="right"))+offset
  if j>=len(D)-1:continue
  assert D[j]>z.release_date
  local=bool(j>=60 and np.log(adj[["510300","510500"]].iloc[j]/adj[["510300","510500"]].iloc[j-60]).mean()>0)
  out.append(dict(index=j,month=z.month,release_date=z.release_date,signal_date=D[j],state=z.state,lag_state=z.lag_state,loan_falling=z.loan_falling,gov_rising=z.gov_rising,tsf_falling=z.tsf_falling,gap_widening=z.gap_widening,loan_delta=z.loan_delta,gov_delta=z.gov_delta,tsf_delta=z.tsf_delta,local_trend=local))
 E=pd.DataFrame(out);assert E["index"].is_unique and E["index"].is_monotonic_increasing;return E
def active(E,p):
 if p=="fiscal_divergence":return E.state.ne("fiscal_led_loan_slowing")
 if p=="loan_falling":return ~E.loan_falling
 if p=="tsf_falling":return ~E.tsf_falling
 if p=="gov_rising":return ~E.gov_rising
 if p=="gap_widening":return ~E.gap_widening
 if p=="lagged_divergence":return E.lag_state.ne("fiscal_led_loan_slowing")
 if p=="local_only":return E.local_trend
 if p=="passive":return np.ones(len(E),bool)
 raise ValueError(p)
def plan(adj,E,p,code):
 valid=np.arange(len(adj))>=int(E["index"].iloc[0]);t=pd.Series("",index=adj.index);state=pd.Series("warmup",index=adj.index);t.loc[E.signal_date]=np.where(active(E,p),code,"");state.loc[E.signal_date]=E.state.to_numpy()
 return pd.DataFrame(dict(state=state,state_target=t,valid=valid),index=adj.index)
def pair(a,b):
 v=(np.log1p(a)-np.log1p(b)).groupby(a.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(4000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(4000,-1)[:,:n];q=v[ix].sum(1)
 return dict(months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(q,.025),hi=np.quantile(q,.975))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_pboc_credit_stock_vintage_20270102"
 vfile=src/"monthly_vintages_v3.csv";vp=json.loads((src/"proof.json").read_text());assert sha(vfile)==vp["vintage_sha"];V=classify(pd.read_csv(vfile));cut=50;pd.testing.assert_frame_equal(classify(pd.read_csv(vfile).iloc[:cut]),V.iloc[:cut]);v2=pd.read_csv(vfile);v2.loc[cut:,"loan_yoy"]=99.;pd.testing.assert_frame_equal(classify(v2).iloc[:cut],V.iloc[:cut])
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);(o/"base_source_recovery_proof.json").write_bytes((o/"source_recovery_proof.json").read_bytes());c,z,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;acts["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"verified_growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 R=[];O=[];S=[];K=[];D=[];T=[]
 for off in (0,5):
  E=schedule(adj,V,off);assert len(E)==83;Q=set(E["index"]);pd.testing.assert_frame_equal(E[E["index"]<899].reset_index(drop=True),schedule(adj.iloc[:900],V,off).reset_index(drop=True))
  for p in POLICIES:E["active_"+p]=active(E,p)
  E["offset"]=off;D.append(E)
  for code in CODES:
   W={p:plan(adj,E,p,code) for p in POLICIES}
   for p in POLICIES:assert np.array_equal(W[p].loc[E.signal_date].state_target.ne(""),E["active_"+p])
   for cap in (30000,50000):
    for pressure in (False,True):
     paths={}
     for p in POLICIES:
      v,b=execute(cl,W[p],bars,acts,q,cap,pressure,schedule=Q);key=dict(offset=off,code=code,capital=cap,pressure=pressure,policy=p);paths[p]=v.set_index("date").ret
      for k,val in key.items():v[k]=val;b[k]=val
      R.append(v);O.append(b)
      for per,g in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
       S.append(dict(**key,period=per,**m.stats(g),turnover=g.gross_turn.sum()/cap,fees=g.fees.sum()/cap,active=(g.qty>0).mean()))
       for st,h in g.groupby("state"):T.append(dict(**key,period=per,state=st,days=len(h),log_return=np.log1p(h.ret).sum(),fees=h.fees.sum()/cap))
     for p in POLICIES[1:]:
      aa=paths["fiscal_divergence"];bb=paths[p];assert aa.index.equals(bb.index)
      for per,mask in [("all",np.ones(len(aa),bool)),("pre2024",aa.index<"2024-01-01"),("2024+",aa.index>="2024-01-01"),("2026",aa.index>="2026-01-01")]:
       K.append(dict(offset=off,code=code,capital=cap,pressure=pressure,period=per,policy="fiscal_divergence",control=p,**pair(aa[mask],bb[mask])))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D);T=pd.DataFrame(T)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for off,g in B.groupby("offset"):assert set(g.signal_date).issubset(set(D[D.offset==off].signal_date))
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decision_calendar",D),("state_attribution",T),("vintage_states",V[["month","release_date","state","lag_state","loan_yoy","tsf_yoy","gov_yoy","corp_yoy","loan_delta","tsf_delta","gov_delta","gov_loan_gap"]])]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),maxerr=float(A.error.max()),decision_rows=len(D),states=V[V.month>="2020-01"].state.value_counts().to_dict(),vintage_sha=sha(vfile),prefix_future_tests=True,strict_after_publication=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&S.pressure&S.period.isin(["all","2024+"])].round(4).to_string(index=False));print(K[(K.capital==50000)&K.pressure&(K.period=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()


