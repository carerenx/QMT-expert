"""Study507: recent full-source daily proxy calibration before independent old test."""
from pathlib import Path
import argparse,importlib.util,inspect,json,math
import numpy as np,pandas as pd
P=("value_growth","valuation","consensus","passive300","passive500","equal")
CODES=("510300","510500")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 d=r/"dot_v2_full_recent_value_growth_sensitivity_20270102"
 s=module(d/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py")
 E0=pd.read_csv(d/"decisions.csv",dtype={p:str for p in P if p!="equal"});actual=pd.read_csv(d/"daily.csv")
 cl,A,bars,ac,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);data={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 eng=inspect.getsource(style.proxy).replace("cap,slip):","cap,slip,schedule):").replace("if (i-first-1)%STEP==0:","if (i-1) in schedule:");exec(compile(eng,"monthly_proxy_execution","exec"),dict(np=np,pd=pd,math=math,CODES=CODES),globals())
 R=[];O=[];S=[];K=[];CAL=[];exact=0
 for off in range(5):
  E=E0[E0.offset==off].copy();Q=set(E["index"]);W={p:s.plan(A,E,p) for p in P if p!="equal"}
  for cap in (30000,50000):
   for slip in (.0015,.003):
    paths={}
    for p in P:
     if p=="equal":
      a,b=proxy(data,W["passive300"],ac,cap//2,slip,Q);c,d0=proxy(data,W["passive500"],ac,cap-cap//2,slip,Q);u=style.equal(a,c,cap);b=pd.concat([b,d0],ignore_index=True)
     else:u,b=proxy(data,W[p],ac,cap,slip,Q)
     if p in ("passive300","passive500"):
      code="510300" if p=="passive300" else "510500";a0,_=base.simulate(data[code],W[p],ac[code],code,cap,Q,slip);cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
     aa=actual[(actual.offset==off)&(actual.capital==cap)&(actual.policy==p)].set_index("date");bb=u.set_index("date");assert aa.index.equals(bb.index);paths[p]=bb.ret;key=dict(offset=off,capital=cap,slip=slip,policy=p)
     for k,v in key.items():u[k]=v;b[k]=v
     R.append(u);O.append(b)
     for win,mask in [("all",np.ones(len(bb),bool)),("early",bb.index<"2024-01-01"),("late",bb.index>="2024-01-01")]:
      a0=aa.ret[mask];b0=bb.ret[mask];CAL.append(dict(**key,window=win,actual_net=np.prod(1+a0)-1,proxy_net=np.prod(1+b0)-1,day_corr=a0.corr(b0)))
    A0=paths["value_growth"]
    for p in P[1:]:
     bb=paths[p];assert A0.index.equals(bb.index)
     for win,mask in [("all",np.ones(len(A0),bool)),("early",A0.index<"2024-01-01"),("late",A0.index>="2024-01-01")]:K.append(dict(offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(A0[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);K=pd.DataFrame(K);CAL=pd.DataFrame(CAL);assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all()
 proof=dict(accounts=R.groupby(["offset","capital","slip","policy"]).ngroups,daily=len(R),fills=len(O),exact_fixed_proxy_rows=exact,maxerr=float(R.error.max()),actual_506_calibration=True,proxy_not_actual=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2))
 for nm,f in [("daily",R),("orders",O),("paired",K),("proxy_calibration",CAL)]:f.to_csv(o/(nm+".csv"),index=False)
 print(proof);print(CAL[(CAL.capital==50000)&(CAL.window=="all")].groupby(["slip","policy"])[["actual_net","proxy_net","day_corr"]].median().round(4).to_string());print(K[(K.capital==50000)&(K.window=="all")].groupby(["slip","control"]).log_alpha.median().round(4))
if __name__=="__main__":main()
