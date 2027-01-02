"""Study506: full historical membership accounting coverage sensitivity of frozen 498 rules."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json
import numpy as np,pandas as pd
P=("consensus","profit_only","revenue_only","joint_growth","absolute_growth","valuation","value_growth","inverse","lagged","momentum","passive300","passive500","equal")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def features(V):
 v=V.copy().sort_values("date").reset_index(drop=True)
 cols=["book_full_gap","earn_full_gap","profit_improve_gap","revenue_improve_gap","both_improve_gap","positive_profit_gap"]
 for c in cols:
  x=v[c];threshold=x.shift(1).rolling(12,min_periods=10).median();v[c+"_vote"]=np.where(x.notna()&threshold.notna()&(np.arange(len(v))>=12),np.sign(x-threshold),np.nan)
 return v
def sequence(v,book,earn=None,inverse=False):
 out=[];cur="510500" if inverse else "510300"
 for i in range(len(v)):
  b=v[book+"_vote"].iloc[i];e=b if earn is None else v[earn+"_vote"].iloc[i]
  if b>0 and e>0:cur="510300" if inverse else "510500"
  elif b<0 and e<0:cur="510500" if inverse else "510300"
  out.append(cur)
 return out
def schedule(A,F,off):
 F=F.copy()
 F["consensus"]=sequence(F,"profit_improve_gap","revenue_improve_gap");F["profit_only"]=sequence(F,"profit_improve_gap");F["revenue_only"]=sequence(F,"revenue_improve_gap");F["joint_growth"]=sequence(F,"both_improve_gap")
 F["valuation"]=sequence(F,"book_full_gap","earn_full_gap")
 F["inverse"]=sequence(F,"profit_improve_gap","revenue_improve_gap",True);F["lagged"]=F.consensus.shift(1,fill_value="510300")
 for name,K in [("absolute_growth",["profit_improve_gap","revenue_improve_gap"]),("value_growth",["profit_improve_gap_vote","revenue_improve_gap_vote","book_full_gap_vote","earn_full_gap_vote"])]:
  cur="510300";out=[]
  for i,row in F.iterrows():
   vals=row[K].to_numpy(float)
   if (vals>0).all():cur="510500"
   elif (vals<0).all():cur="510300"
   out.append(cur)
  F[name]=out
 records=[];idx=A.index
 for i,row in F.iterrows():
  if i<24:continue
  j=idx.searchsorted(row.date,side="right")+off
  if j>=len(idx)-1:continue
  assert idx[j]>row.date
  state="small_improvement" if row.profit_improve_gap_vote>0 and row.revenue_improve_gap_vote>0 else ("large_improvement" if row.profit_improve_gap_vote<0 and row.revenue_improve_gap_vote<0 else "ambiguous_hold")
  d=dict(index=int(j),source_date=row.date,date=idx[j],state=state,valid_source=bool(row.valid_growth) if pd.notna(row.valid_growth) else False,**{p:row[p] for p in ("consensus","profit_only","revenue_only","joint_growth","absolute_growth","valuation","value_growth","inverse","lagged")})
  d["momentum"]=A[["510300","510500"]].pct_change(60).iloc[j].idxmax();d["passive300"]="510300";d["passive500"]="510500";records.append(d)
 e=pd.DataFrame(records);assert e["index"].is_unique and e["index"].is_monotonic_increasing
 return e
def plan(A,E,p):
 idx=A.index;valid=np.arange(len(idx))>=E["index"].iloc[0];t=pd.Series("",index=idx);s=pd.Series("warmup",index=idx)
 t.loc[E.date]=E[p].to_numpy();s.loc[E.date]=E.state.to_numpy()
 return pd.DataFrame(dict(state=s,state_target=t,valid=valid),index=idx)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 old=r/"dot_v2_full_recent_earnings_breadth_source_20270102"/"relative_monthly.csv";new=r/"dot_v2_full_index_valuation_source_20270102"/"relative_monthly.csv";V=pd.read_csv(new).merge(pd.read_csv(old),on="date",how="left",validate="one_to_one");assert len(V)==84
 F=features(V);c=48;pd.testing.assert_frame_equal(F.iloc[:c],features(V.iloc[:c]));M=V.copy();M.loc[c:,"profit_improve_gap"]=100;M.loc[c:,"revenue_improve_gap"]=-100;pd.testing.assert_frame_equal(F.iloc[:c],features(M).iloc[:c])
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py")
 cl,A,bars,ac,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q)
 engine=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(engine,"monthly_execution","exec"),dict(np=np,pd=pd,math=__import__("math"),GRID=x.GRID),globals())
 R=[];O=[];S=[];K=[];D=[];U=[];exact=0;
 prior=pd.read_csv(r/"dot_v2_relative_earnings_state_rotation_20270102"/"daily.csv",dtype={"target":str,"pos":str}).fillna({"target":"","pos":""})
 for off in range(5):
  E=schedule(A,F,off);cut=1000;pd.testing.assert_frame_equal(E[E["index"]<cut-1].reset_index(drop=True),schedule(A.iloc[:cut],F,off).reset_index(drop=True))
  E["offset"]=off;D.append(E);Q=set(E["index"]);W={p:plan(A,E,p) for p in P if p!="equal"}
  for cap in (30000,50000):
   paths={}
   for p in P:
    if p=="equal":
     a,b=execute(cl,W["passive300"],bars,ac,q,cap//2,True,schedule=Q);c,d=execute(cl,W["passive500"],bars,ac,q,cap-cap//2,True,schedule=Q);u=style.equal(a,c,cap);b=pd.concat([b,d],ignore_index=True)
    else:u,b=execute(cl,W[p],bars,ac,q,cap,True,schedule=Q)
    key=dict(offset=off,capital=cap,policy=p);paths[p]=u.set_index("date").ret
    a0=prior[(prior.offset==off)&(prior.capital==cap)&(prior.policy==p)].reset_index(drop=True);assert u.date.equals(a0.date)
    if p in ("valuation","momentum","passive300","passive500","equal"):
     cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
    for win,mask in [("all",np.ones(len(u),bool)),("early",u.date<"2024-01-01"),("late",u.date>="2024-01-01")]:
     uu=u[mask];bb=a0[mask];U.append(dict(**key,window=win,full_net=np.prod(1+uu.ret)-1,fixed_net=np.prod(1+bb.ret)-1,**z.pair(uu.set_index("date").ret,bb.set_index("date").ret)))
    for k,val in key.items():u[k]=val;b[k]=val
    R.append(u);O.append(b)
    for window,mask in [("all",np.ones(len(u),bool)),("early",u.date<"2024-01-01"),("late",u.date>="2024-01-01")]:
     a=u[mask];S.append(dict(**key,window=window,**base.stats(a,cap),turnover=a.gross_turn.sum()/cap))
   for p in P[1:]:
    aa=paths["consensus"];bb=paths[p];assert aa.index.equals(bb.index)
    for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:K.append(dict(offset=off,capital=cap,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["capital","window","policy"]):T.append(dict(zip(["capital","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["capital","window","control"]):T.append(dict(zip(["capital","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T),("coverage_comparison",pd.DataFrame(U))]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,source_sha={p.name+str(i):sha(p) for i,p in enumerate((new,old))},offsets=5,actual_only_2022_onward=True,independent_pre2020_not_available=True,exact_unaffected_498_rows=exact,full_historical_finance_source=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()


