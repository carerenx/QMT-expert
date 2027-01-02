"""Study457: point-in-time domestic PMI demand / finished-inventory diffusion regime.
Monthly calendar execution with actual China 5m ETF bars, no later-vintage data."""
from pathlib import Path
import argparse,json,hashlib,importlib.util,inspect,math
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("mapped","same300","same500","same159915","inverse","all_in_mapped","demand500","inventory500","lagged500","local500","passive300","passive500","passive159915")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def classify(V):
 v=V.copy().sort_values("month").reset_index(drop=True)
 assert v.month.tolist()==pd.period_range(v.month.iloc[0],v.month.iloc[-1],freq="M").astype(str).tolist()
 assert pd.to_datetime(v.release_date).is_monotonic_increasing
 v["inventory_delta"]=(v.finished_inventory-v.finished_inventory.shift(1)).round(1)
 v["state"]=np.where(v.new_orders>=50,np.where(v.inventory_delta>0,"expansion_inventory_rise","expansion_inventory_slow"),np.where(v.inventory_delta>0,"contraction_inventory_rise","contraction_inventory_slow"))
 v.loc[v.inventory_delta.isna(),"state"]="unknown"
 v["prev_state"]=v.state.shift(1)
 return v
def schedule(adj,V,offset):
 D=pd.Index(adj.index);out=[]
 for z in V.itertuples():
  if z.month<"2019-12":continue
  j=int(D.searchsorted(z.release_date,side="right"))+offset
  if j>=len(D)-1:continue
  d=D[j];assert d>z.release_date
  local=bool(j>=60 and np.log(adj[["510300","510500"]].iloc[j]/adj[["510300","510500"]].iloc[j-60]).mean()>0)
  out.append(dict(index=j,month=z.month,release_date=z.release_date,signal_date=d,state=z.state,prev_state=z.prev_state,new_orders=z.new_orders,finished_inventory=z.finished_inventory,inventory_delta=z.inventory_delta,local_trend=local))
 E=pd.DataFrame(out);assert E.index.is_unique and E["index"].is_unique and E["index"].is_monotonic_increasing
 return E
def targets(E,policy):
 risk=E.state.eq("contraction_inventory_rise")
 exp=E.state.eq("expansion_inventory_slow")
 if policy=="mapped":return np.where(risk,"",np.where(exp,"510500","510300"))
 if policy=="same300":return np.where(risk,"","510300")
 if policy=="same500":return np.where(risk,"","510500")
 if policy=="same159915":return np.where(risk,"","159915")
 if policy=="inverse":return np.where(risk,"",np.where(exp,"510300","510500"))
 if policy=="all_in_mapped":return np.where(exp,"510500","510300")
 if policy=="demand500":return np.where(E.new_orders>=50,"510500","")
 if policy=="inventory500":return np.where(E.inventory_delta<=0,"510500","")
 if policy=="lagged500":return np.where(E.prev_state.eq("contraction_inventory_rise"),"","510500")
 if policy=="local500":return np.where(E.local_trend,"510500","")
 if policy.startswith("passive"):
  c=policy[len("passive"):];c="510"+c if len(c)==3 else c;return np.repeat(c,len(E))
 raise ValueError(policy)
def plan(adj,E,policy):
 idx=adj.index;t=pd.Series("",index=idx);state=pd.Series("warmup",index=idx);valid=np.arange(len(idx))>=int(E["index"].iloc[0]);t.loc[E.signal_date]=targets(E,policy);state.loc[E.signal_date]=E.state.to_numpy()
 return pd.DataFrame(dict(state=state,state_target=t,valid=valid),index=idx)
def pair(a,b):
 v=(np.log1p(a)-np.log1p(b)).groupby(a.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(4000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(4000,-1)[:,:n];q=v[ix].sum(1)
 return dict(months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(q,.025),hi=np.quantile(q,.975))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_nbs_pmi_vintage_20270102"
 vfile=src/"vintage.csv";vproof=json.loads((src/"vintage_proof.json").read_text());assert sha(vfile)==vproof["vintage_sha"]
 V=classify(pd.read_csv(vfile));cut=50;pd.testing.assert_frame_equal(V.iloc[:cut],classify(pd.read_csv(vfile).iloc[:cut]))
 v2=pd.read_csv(vfile);v2.loc[cut:,"finished_inventory"]=99.;pd.testing.assert_frame_equal(V.iloc[:cut],classify(v2).iloc[:cut])
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,audit=m.load(r);x.repair_sources(r,o,cl,bars,q);(o/"base_source_recovery_proof.json").write_bytes((o/"source_recovery_proof.json").read_bytes());(o/"base_source_recovery.csv").write_bytes((o/"source_recovery.csv").read_bytes());c,z,ac,qual,au=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;acts["159915"]=ac;q["159915"]=qual;audit.append(au)
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]')
 exec(compile(repair,"fixed_source_repair","exec"),globals());meta=repair_sources(r,o,cl,bars,q);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
 # Same witnessed trade engine, only change schedule gating from fixed sessions to publication decision indices.
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:")
 exec(compile(engine,"monthly_release_calendar_execution","exec"),globals())
 R=[];O=[];S=[];K=[];D=[];T=[]
 for off in (0,5):
  E=schedule(adj,V,off);Q=set(E["index"]);assert len(E)==84
  short=schedule(adj.iloc[:900],V,off)
  pd.testing.assert_frame_equal(E[E["index"]<899].reset_index(drop=True),short.reset_index(drop=True))
  W={p:plan(adj,E,p) for p in POLICIES}
  for p in ("same300","same500","same159915","inverse"):assert np.array_equal(W[p].state_target.ne(""),W["mapped"].state_target.ne(""))
  for p in POLICIES:E[p]=targets(E,p)
  E["offset"]=off;D.append(E)
  for cap in (30000,50000):
   for pressure in (False,True):
    paths={}
    for p in POLICIES:
     v,b=execute(cl,W[p],bars,acts,q,cap,pressure,schedule=Q);key=dict(offset=off,capital=cap,pressure=pressure,policy=p)
     paths[p]=v.set_index("date").ret
     for k,val in key.items():v[k]=val;b[k]=val
     R.append(v);O.append(b)
     for period,g in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(g),turnover=g.gross_turn.sum()/cap,fees=g.fees.sum()/cap,active=(g.qty>0).mean()))
      for state,h in g.groupby("state"):T.append(dict(**key,period=period,state=state,days=len(h),log_return=np.log1p(h.ret).sum(),fees=h.fees.sum()/cap))
    pairs=[("mapped",p) for p in POLICIES if p!="mapped"]+[("same500",p) for p in ("passive500","demand500","inventory500","lagged500","local500")]+[("same300","passive300"),("same159915","passive159915")]
    for po,p in pairs:
     a0,b0=paths[po],paths[p];assert a0.index.equals(b0.index)
     for period,mask in [("all",np.ones(len(a0),bool)),("pre2024",a0.index<"2024-01-01"),("2024+",a0.index>="2024-01-01"),("2026",a0.index>="2026-01-01")]:
      K.append(dict(offset=off,capital=cap,pressure=pressure,period=period,policy=po,control=p,**pair(a0[mask],b0[mask])))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D);T=pd.DataFrame(T)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for off,g in B.groupby("offset"):assert set(g.signal_date).issubset(set(D[D.offset==off].signal_date))
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decision_calendar",D),("state_attribution",T),("vintage_states",V[["month","release_date","state","prev_state","new_orders","finished_inventory","inventory_delta"]])]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),maxerr=float(A.error.max()),decision_rows=len(D),states=V[V.month>="2020-01"].state.value_counts().to_dict(),vintage_sha=sha(vfile),prefix_future_tests=True,strict_after_publication=True,calendar_not_fixed_session=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&S.pressure&S.period.isin(["all","2024+"])].round(4).to_string(index=False));print(K[(K.capital==50000)&K.pressure&(K.period=="all")&K.policy.isin(["mapped","same500","same159915"])].round(4).to_string(index=False))
if __name__=="__main__":main()

