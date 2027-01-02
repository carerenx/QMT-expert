"""Study499: selected comparator value-growth consensus rigorous retrospective controls."""
from pathlib import Path
import argparse,importlib.util,inspect,json,math
import numpy as np,pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 d=r/"dot_v2_relative_earnings_state_rotation_20270102";E0=pd.read_csv(d/"decisions.csv",dtype={"value_growth":str,"passive300":str,"passive500":str});prior=pd.read_csv(d/"daily.csv",dtype={"target":str,"pos":str}).fillna({"target":"","pos":""})
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py");s=module(d/"strategy.py");match=module(r/"dot_v2_ppi_contrarian_matched_20270102"/"strategy.py")
 cl,A,bars,ac,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q)
 eng=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(eng,"monthly_execution","exec"),dict(np=np,pd=pd,math=math,GRID=x.GRID),globals())
 R=[];O=[];S=[];K=[];Y=[];U=[];D=[];exact=0
 for off in range(5):
  E=E0[E0.offset==off].copy().reset_index(drop=True);E["condition"]=E.value_growth=="510500";E["signal_date"]=E.date;Q=set(E["index"]);b0=E.condition.to_numpy()
  # Exact per-year count/days/switch/endpoints, second family also same positive relative 60d price-trend count.
  rel=A["510500"]/A["510300"];ratio=pd.DataFrame({"510300":rel,"510500":rel},index=A.index)
  supports={}
  for mode in ("year_exact","year_trend"):
   paths,audit,L,tr,count=match.match(E,A.index,ratio,mode);audit["offset"]=off;Y.append(audit);U.append(dict(offset=off,mode=mode,combinations=count,controls=len(paths)));supports[mode]=paths
  for cap in (30000,50000):
   specs={"candidate":E.value_growth.to_numpy(),"candidate_lag":E.value_growth.shift(1,fill_value="510300").to_numpy()}
   for mode,paths in supports.items():
    for j,b in enumerate(paths):specs[mode+"_"+str(j)]=np.where(b,"510500","510300")
   # Frozen previous controls tested directly from prior exact actual ledgers.
   paths={}
   last=int(E["index"].iloc[0]);frac=float(np.dot(b0.astype(int),L)/L.sum());sub=int(round(cap*frac));assert 0<sub<cap
   for po,aa in specs.items():
    H=E.copy();H[po]=aa;u,b=execute(cl,s.plan(A,H,po),bars,ac,q,cap,True,schedule=Q)
    if po=="candidate":
     a0=prior[(prior.offset==off)&(prior.capital==cap)&(prior.policy=="value_growth")].reset_index(drop=True);cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols].fillna({"target":"","pos":""}),a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
    key=dict(offset=off,capital=cap,policy=po);paths[po]=u.set_index("date").ret
    for k,v in key.items():u[k]=v;b[k]=v
    R.append(u);O.append(b)
    if po.startswith("year_") and cap==50000:
     for i,val in enumerate(aa):D.append(dict(offset=off,policy=po,date=E.date.iloc[i],original=E.value_growth.iloc[i],control=val,duration=int(L[i]),relative_trend=bool(tr[i])))
   a,b=execute(cl,s.plan(A,E,"passive300"),bars,ac,q,cap-sub,True,schedule=Q);c,d0=execute(cl,s.plan(A,E,"passive500"),bars,ac,q,sub,True,schedule=Q);u=style.equal(a,c,cap);b=pd.concat([b,d0],ignore_index=True);key=dict(offset=off,capital=cap,policy="static_exposure_match")
   paths["static_exposure_match"]=u.set_index("date").ret
   for k,v in key.items():u[k]=v;b[k]=v
   R.append(u);O.append(b)
   for po in ["consensus","valuation","equal","passive300","passive500","momentum","inverse"]:
    a=prior[(prior.offset==off)&(prior.capital==cap)&(prior.policy==po)].set_index("date");paths[po]=a.ret
   aa=paths["candidate"]
   for po,bb in paths.items():
    if po=="candidate":continue
    assert aa.index.equals(bb.index)
    for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:
     K.append(dict(offset=off,capital=cap,control=po,window=win,planned_small_days=float(frac),candidate_net=np.prod(1+aa[mask])-1,control_net=np.prod(1+bb[mask])-1,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);K=pd.DataFrame(K);D=pd.DataFrame(D);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all()
 K["family"]=K.control.str.replace(r"_(\d+)$","",regex=True)
 for key,f in K.groupby(["offset","capital","window","family"]):T.append(dict(zip(["offset","capital","window","family"],key))|dict(n=len(f),candidate=f.candidate_net.iloc[0],control_median=f.control_net.median(),median_relative=f.log_alpha.median(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("paired",K),("comparison",T),("year_support",pd.concat(Y,ignore_index=True)),("support",pd.DataFrame(U)),("decision_placebos",D)]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=R.groupby(["offset","capital","policy"]).ngroups,daily=len(R),fills=len(O),maxerr=float(R.error.max()),exact_498_candidate_rows=exact,retrospective_matched_controls=True,selected_comparator_not_independent=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(pd.DataFrame(U).to_string(index=False));print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

