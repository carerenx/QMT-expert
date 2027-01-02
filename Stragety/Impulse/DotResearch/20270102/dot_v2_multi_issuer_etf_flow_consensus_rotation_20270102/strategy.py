"""Study511: same-index issuer consensus absorption style allocation."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
P=("absorb","single_absorb","other_absorb","flow_only","peer_breadth","reversal","momentum","confirmation","inverse","lagged","passive300","passive500","equal")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def create(A,V,H):
 w=V.pivot(index="date",columns="code",values="shares_10k")[list(CODES)].sort_index()
 f=np.log(w/w.shift(1));f.loc[f.index.str[:7].isin(["2015-04","2022-08"]),"510500"]=np.nan
 M=A[list(CODES)].copy();M["month"]=M.index.str[:7];k=M.groupby("month").tail(1)[list(CODES)];r=np.log(k/k.shift(1))
 D=H.set_index("date").reindex(k.index).copy();D["r300"]=r["510300"];D["r500"]=r["510500"];D["price_rel"]=D.r500-D.r300
 D["valid"]=D.valid.fillna(False).astype(bool)&D.price_rel.notna()
 D["flow300"]=D.large_median;D["flow500"]=D.small_median;D["flow_rel"]=D.flow500-D.flow300
 D["s300"]=f["510300"].reindex(D.index);D["s500"]=f["510500"].reindex(D.index);D["single_valid"]=D[["s300","s500","price_rel"]].notna().all(axis=1)
 D["other_valid"]=(D.large_other_n>=1)&(D.small_other_n>=1)&D.price_rel.notna()
 return D
def schedule(A,F,off):
 R=[];idx=A.index;cur={p:"510300" for p in P if p not in ("passive300","passive500","equal","lagged")};cur["inverse"]="510500"
 previous="510300"
 for i,(date,row) in enumerate(F.iterrows()):
  if i==0:continue
  j=idx.searchsorted(date,side="right")+off
  if j>=len(idx)-1:continue
  assert idx[j]>date
  state="unknown_hold";v=row.price_rel
  if row.single_valid:
   f=row.s500-row.s300
   if row.s500>0 and f>0 and v<0:cur["single_absorb"]="510500"
   elif row.s300>0 and f<0 and v>0:cur["single_absorb"]="510300"
  if row.other_valid:
   f=row.small_other_median-row.large_other_median
   if row.small_other_median>0 and f>0 and v<0:cur["other_absorb"]="510500"
   elif row.large_other_median>0 and f<0 and v>0:cur["other_absorb"]="510300"
  if row.valid:
   f=row.flow_rel
   small=row.flow500>0 and f>0 and v<0 and row.small_creation_breadth>.5
   large=row.flow300>0 and f<0 and v>0 and row.large_creation_breadth>.5
   if small:cur["absorb"]="510500";cur["inverse"]="510300";state="small_consensus_absorption"
   elif large:cur["absorb"]="510300";cur["inverse"]="510500";state="large_consensus_absorption"
   else:state="ambiguous_hold"
   if f>0:cur["flow_only"]="510500"
   elif f<0:cur["flow_only"]="510300"
   if row.small_creation_breadth>row.large_creation_breadth:cur["peer_breadth"]="510500"
   elif row.small_creation_breadth<row.large_creation_breadth:cur["peer_breadth"]="510300"
   if v<0:cur["reversal"]="510500";cur["momentum"]="510300"
   elif v>0:cur["reversal"]="510300";cur["momentum"]="510500"
   if row.flow500>0 and f>0 and v>0 and row.small_creation_breadth>.5:cur["confirmation"]="510500"
   elif row.flow300>0 and f<0 and v<0 and row.large_creation_breadth>.5:cur["confirmation"]="510300"
  d=dict(index=int(j),source_date=date,date=idx[j],state=state,valid_source=bool(row.valid),**cur,lagged=previous,passive300="510300",passive500="510500")
  previous=cur["absorb"];R.append(d)
 E=pd.DataFrame(R);assert E["index"].is_unique and E["index"].is_monotonic_increasing
 return E
def plan(A,E,p):
 idx=A.index;valid=np.arange(len(idx))>=E["index"].iloc[0];t=pd.Series("",index=idx);s=pd.Series("warmup",index=idx);t.loc[E.date]=E[p].to_numpy();s.loc[E.date]=E.state.to_numpy()
 return pd.DataFrame(dict(state=s,state_target=t,valid=valid),index=idx)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_sse_etf_monthly_share_flow_source_20270102"/"shares_monthly.csv";V=pd.read_csv(src,dtype={"code":str});assert len(V)==290; hs=r/"dot_v2_multi_issuer_etf_creation_source_20270102"/"group_flow.csv";H=pd.read_csv(hs);assert len(H)==145
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");older=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py")
 data0,A0,ac0,audit=older.prepare(r,r/"dot_v2_older_independent_source_20270102");A0=A0.loc[A0.index<="2019-12-31"];audit.to_csv(o/"older_source_audit.csv",index=False)
 cl,A1,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 eng=inspect.getsource(x.execute).replace("step=10","schedule=None").replace("if (i-start)%step==0:","if (i-1) in schedule:");exec(compile(eng,"monthly_execution","exec"),dict(np=np,pd=pd,math=math,GRID=x.GRID),globals())
 eng2=inspect.getsource(style.proxy).replace("cap,slip):","cap,slip,schedule):").replace("if (i-first-1)%STEP==0:","if (i-1) in schedule:");exec(compile(eng2,"monthly_proxy_execution","exec"),dict(np=np,pd=pd,math=math,CODES=CODES),globals())
 R=[];O=[];S=[];K=[];D=[];CAL=[];actual={};exact=0;single_exact=0
 prior=pd.read_csv(r/"dot_v2_etf_share_creation_absorption_rotation_20270102"/"daily.csv",dtype={"target":str,"pos":str}).fillna({"target":"","pos":""})
 for source,A,data,ac in [("old_proxy",A0,data0,ac0),("recent_actual",A1,None,ac1),("recent_proxy",A1,data1,ac1)]:
  F=create(A,V,H);cut=F.index[24];t=V.copy();t.loc[t.date>cut,"shares_10k"]*=100;h=H.copy();h.loc[h.date>cut,"large_median"]=99;pd.testing.assert_frame_equal(F.loc[:cut],create(A,t,h).loc[:cut])
  for off in range(5):
   E=schedule(A,F,off);c=F.index[24];Ea=schedule(A,F.loc[:c],off);pd.testing.assert_frame_equal(E[E.source_date<=c].reset_index(drop=True),Ea.reset_index(drop=True))
   E["source"]=source;E["offset"]=off;D.append(E);Q=set(E["index"]);W={p:plan(A,E,p) for p in P if p!="equal"}
   for cap in (30000,50000):
    for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
     paths={}
     def run(w,c):return execute(cl,w,bars,ac,q,c,True,schedule=Q) if data is None else proxy(data,w,ac,c,slip,Q)
     for p in P:
      if p=="equal":
       a,b=run(W["passive300"],cap//2);c,d=run(W["passive500"],cap-cap//2);u=style.equal(a,c,cap);b=pd.concat([b,d],ignore_index=True)
      else:u,b=run(W[p],cap)
      if data is not None and p in ("passive300","passive500"):
       code="510300" if p=="passive300" else "510500";a0,_=base.simulate(data[code],W[p],ac[code],code,cap,Q,slip);cols=["date","qty","cash","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols],a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);exact+=len(u)
      if p=="single_absorb":
       a0=prior[(prior.source==source)&(prior.offset==off)&(prior.capital==cap)&(prior.slip==slip)&(prior.policy=="absorb")].reset_index(drop=True);cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"];pd.testing.assert_frame_equal(u[cols].fillna({"target":"","pos":""}),a0[cols],check_dtype=False,rtol=1e-10,atol=1e-8);single_exact+=len(u)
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
      aa=paths["absorb"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,mask in [("all",np.ones(len(aa),bool)),("early",aa.index<("2017-01-01" if source=="old_proxy" else "2024-01-01")),("late",aa.index>=("2017-01-01" if source=="old_proxy" else "2024-01-01"))]:K.append(dict(source=source,offset=off,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["source","capital","slip","window","policy"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["source","capital","slip","window","control"]):T.append(dict(zip(["source","capital","slip","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in [("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T),("proxy_calibration",CAL)]:f.to_csv(o/(name+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,exact_fixed_proxy_rows=exact,source_sha=sha(src),group_source_sha=sha(hs),exact_509_single_rows=single_exact,old_proxy_not_actual=True,split_months_unknown=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

