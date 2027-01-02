"""Study504: fixed four-vote value-growth comparator independent earlier proxy."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
P=("candidate","valuation","growth","candidate_lag","candidate_inverse","passive300","passive500","equal")
CODES=("510300","510500")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 s=module(r/"dot_v2_relative_earnings_state_rotation_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");older=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py")
 exec(compile(inspect.getsource(s.schedule).replace('.pct_change(60).iloc[j].idxmax()','.pct_change(60).iloc[j].fillna(0).idxmax()'),"unused_momentum_warmup","exec"),s.__dict__)
 src=r/"dot_v2_older_relative_value_growth_source_20270102"/"relative_monthly.csv";V0=pd.read_csv(src);assert len(V0)==84 and V0.date.iloc[0].startswith("2013") and V0.date.iloc[-1]=="2019-12-31"
 # 498 starts relative growth after 12 elapsed source months; exactly reproduce two-year burn-in.
 V0.loc[:11,[k for k in V0.columns if k in ("profit_improve_gap","revenue_improve_gap","both_improve_gap","positive_profit_gap")]]=np.nan;V0.loc[:11,"valid_growth"]=False
 p1=r/"dot_v2_full_index_valuation_source_20270102"/"relative_monthly.csv";p2=r/"dot_v2_relative_earnings_breadth_source_20270102"/"relative_monthly.csv";V1=pd.read_csv(p1).merge(pd.read_csv(p2),on="date",how="left",validate="one_to_one")
 F0=s.features(V0);F1=s.features(V1)
 for V,F in [(V0,F0),(V1,F1)]:
  cut=48;pd.testing.assert_frame_equal(F.iloc[:cut],s.features(V.iloc[:cut]));t=V.copy();t.loc[cut:,["book_full_gap","earn_full_gap","profit_improve_gap","revenue_improve_gap"]]=100;pd.testing.assert_frame_equal(F.iloc[:cut],s.features(t).iloc[:cut])
 data0,A0,ac0,audit=older.prepare(r,r/"dot_v2_older_independent_source_20270102");A0=A0.loc[A0.index<="2019-12-31"];audit.to_csv(o/"older_source_audit.csv",index=False)
 cl,A1,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_execution","exec"),dict(np=np,pd=pd,math=math,GRID=x.GRID),globals())
 engine2=inspect.getsource(style.proxy).replace("cap,slip):","cap,slip,schedule):").replace("if (i-first-1)%STEP==0:","if (i-1) in schedule:");exec(compile(engine2,"monthly_proxy_execution","exec"),dict(np=np,pd=pd,math=math,CODES=CODES),globals())
 prior=pd.read_csv(r/"dot_v2_relative_earnings_state_rotation_20270102"/"daily.csv",dtype={"target":str,"pos":str}).fillna({"target":"","pos":""})
 R=[];O=[];S=[];K=[];D=[];CAL=[];actual={};exact=0;proxy_exact=0
 for source,A,F,data,ac in [("old_proxy",A0,F0,data0,ac0),("recent_actual",A1,F1,None,ac1),("recent_proxy",A1,F1,data1,ac1)]:
  for off in range(5):
   E=s.schedule(A,F,off);E["candidate"]=E.value_growth;E["growth"]=E.consensus;E["candidate_lag"]=E.candidate.shift(1,fill_value="510300");E["candidate_inverse"]=np.where(E.candidate=="510500","510300","510500");E["source"]=source;E["offset"]=off;D.append(E);Q=set(E["index"]);W={p:s.plan(A,E,p) for p in P if p!="equal"}
   for cap in (30000,50000):
    for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
     paths={}
     def run(w,c):return execute(cl,w,bars,ac,q,c,True,schedule=Q) if data is None else proxy(data,w,ac,c,slip,Q)
     for p in P:
      if p=="equal":
       a,b=run(W["passive300"],cap//2);c,d=run(W["passive500"],cap-cap//2);u=style.equal(a,c,cap);b=pd.concat([b,d],ignore_index=True)
      else:u,b=run(W[p],cap)
      if source=="recent_actual" and p in ("candidate","valuation","growth","passive300","passive500"):
       po={"candidate":"value_growth","growth":"consensus"}.get(p,p);a0=prior[(prior.offset==off)&(prior.capital==cap)&(prior.policy==po)].reset_index(drop=True);cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols].fillna({"target":"","pos":""}),a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
      if data is not None and p in ("passive300","passive500"):
       code="510300" if p=="passive300" else "510500";a0,_=base.simulate(data[code],W[p],ac[code],code,cap,Q,slip);cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);proxy_exact+=len(u)
      key=dict(source=source,offset=off,capital=cap,slip=slip,policy=p);paths[p]=u.set_index("date").ret
      for k,v in key.items():u[k]=v;b[k]=v
      R.append(u);O.append(b)
      for win,mask in [("all",np.ones(len(u),bool)),("early",u.date<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",u.date>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:
       a=u[mask];S.append(dict(**key,window=win,**base.stats(a,cap),turnover=a.gross_turn.sum()/cap))
      key0=(off,cap,p)
      if source=="recent_actual":actual[key0]=paths[p]
      if source=="recent_proxy":
       a=actual[key0];assert a.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+a)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=a.corr(paths[p])))
     for p in P[1:]:
      aa=paths["candidate"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",aa.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["source","capital","slip","window","policy"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["source","capital","slip","window","control"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T),("proxy_calibration",CAL)]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,exact_498_actual_rows=exact,exact_fixed_proxy_rows=proxy_exact,source_sha={p.name+str(i):sha(p) for i,p in enumerate((src,p1,p2))},old_proxy_not_actual=True,older_full_historical_finance_coverage_vs_recent_fixed_subset=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

