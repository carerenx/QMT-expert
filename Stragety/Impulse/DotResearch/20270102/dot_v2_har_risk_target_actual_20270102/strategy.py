"""Study548: actual ETF risk targeting with annual frozen price-HAR vs option controls."""
from pathlib import Path
import argparse,importlib.util,json
import numpy as np,pandas as pd
PRODUCT={"IO":"510300","HO":"510050","MO":"159845"}
P=("har_cal","har_plain","har_iv_fallback","har_iv_fixed50","har_matched","fixed_blend","ewma","close60","static75_hold","passive_hold","oracle_hold")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def forecasts(s,f,p,base,har):
 b=base.feat(s,f,p);lr=np.log(s).diff();z=pd.DataFrame(index=s.index)
 for w in (5,20,60):z["rv"+str(w)]=lr.pow(2).rolling(w).mean()*244
 z["target"]=lr.rolling(20,min_periods=20).var().shift(-20)*244;z["label_end"]=pd.Series(z.index,index=z.index).shift(-20)
 z["iv"]=b.atm_close.pow(2);z["ewma"]=b.ewma.pow(2);z["fixed_blend"]=b.blend_close.fillna(b.ewma).pow(2)
 cols=["rv5","rv20","rv60"];reg=z[cols+["ewma","fixed_blend"]].notna().all(axis=1)&(z[cols+["ewma","fixed_blend"]]>0).all(axis=1)
 ok=reg&z.target.notna()&(z.target>0)
 result=[];training=[]
 for year in range(2022,2027):
  cutoff=str(year)+"-01-01";tr=z[ok&(z.index<cutoff)&(z.label_end<cutoff)];trm=tr[tr.iv.notna()&(tr.iv>0)]
  if len(tr)<150 or len(trm)<150:continue
  # All dates with contemporaneously available features, including those without any matured forward outcome.
  te=z[reg&(z.index>=cutoff)&(z.index<str(year+1)+"-01-01")];t0=te[te.iv.notna()&(te.iv>0)]
  assert len(te)>0 and tr.label_end.max()<cutoff and trm.label_end.max()<cutoff
  h,c=har.fit(tr,te,cols);hm,cm=har.fit(trm,te,cols);p0=pd.Series(h,index=te.index);p1=pd.Series(hm,index=te.index)
  combo=p1*cm;mix=p0*c
  iv_scale=float(np.mean(trm.target/trm.iv))
  if len(t0):
   hh,ch=har.fit(trm,t0,cols+["iv"]);combo.loc[t0.index]=hh*ch
   mix.loc[t0.index]=.5*mix.loc[t0.index]+.5*t0.iv*iv_scale
  else:ch=np.nan
  training.append(dict(product=p,year=year,train=len(tr),train_option=len(trm),last_label=tr.label_end.max(),last_option_label=trm.label_end.max(),test=len(te),test_option=len(t0),har_scale=c,matched_scale=cm,har_iv_scale=ch))
  result.append(pd.DataFrame(dict(har_cal=p0*c,har_plain=p0,har_matched=p1*cm,har_iv_fallback=combo,har_iv_fixed50=mix,fixed_blend=te.fixed_blend,ewma=te.ewma,close60=b.close60.loc[te.index].pow(2),atm_close=b.atm_close.loc[te.index],blend_close=b.blend_close.loc[te.index]),index=te.index))
 F=pd.concat(result);assert F.index.is_unique and F.index.is_monotonic_increasing
 return F,pd.DataFrame(training)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 b=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py");h=module(r/"dot_v2_option_forecast_har_quarantine_20270102"/"strategy.py");src=module(r/"dot_v2_option_blend_risk_target_actual_20270102"/"strategy.py")
 f,d,h1,h2=b.read(r);fq=pd.read_csv(r/"dot_cffex_conflict_audit_20270102"/"features_quarantined.csv",index_col="date")
 prior=pd.read_csv(r/"dot_v2_option_forecast_har_quarantine_20270102"/"predictions_local.csv")
 ss=src.actual_sources(r,o);R=[];O=[];D=[];S=[];K=[];T=[];A=[];exact=0
 for product,code in PRODUCT.items():
  F,cal=forecasts(d[product],fq,product,b,h);T.append(cal)
  p0=prior[prior["product"]==product]
  for pol,g in p0.groupby("policy"):
   x=F[pol].reindex(g.date).to_numpy();assert np.allclose(x,g.pred.to_numpy(),atol=1e-12,rtol=1e-10);exact+=len(g)
  # Causal prefix: change future source prices and option rows, never labels that matured before cutoff.
  cut=F.index[len(F)//2];u=d[product].copy();u.loc[u.index>=cut]*=2;v=fq.copy();v.loc[v.index>=cut]=np.nan
  f2,_=forecasts(u,v,product,b,h);pd.testing.assert_frame_equal(F.loc[F.index<cut],f2.loc[f2.index<cut],check_exact=False,atol=1e-10,rtol=1e-10)
  C,ad,B,ac,Q=ss[product];ix=C.index.get_indexer(F.index);assert (ix>=0).all();C=C.loc[F.index];B=B[ix];Q=Q[ix]
  X=pd.DataFrame(index=F.index)
  for p in P[:8]:X[p]=(.20/np.sqrt(F[p])).clip(.25,1.)
  X["static75_hold"]=.75;X["passive_hold"]=1.
  # Existing actual engine logs volatility forecasts (not variance) for EWMA, source IV and fixed blend.
  logF=F[["atm_close","blend_close"]].copy();logF["ewma"]=np.sqrt(F.ewma)
  A.append(dict(product=product,code=code,first=F.index[0],last=F.index[-1],days=len(F),strict=int(Q.sum())))
  for off in range(20):
   for cap in (30000,50000):
    for stress in (.0015,.003):
     paths={}
     for p in P:
      if p=="oracle_hold":w=pd.Series(float(np.clip(expo,.25,1.)),index=F.index)
      else:w=X[p]
      v,orders,dec=src.simulate(C,B,Q,ac,w,logF,off,cap,stress,p)
      if p=="har_cal":expo=v.w.mean()
      key=dict(product=product,code=code,offset=off,capital=cap,stress=stress,policy=p);paths[p]=v.set_index("date").ret
      for obj in (v,orders,dec):
       for k,o0 in key.items():obj[k]=o0
      R.append(v);O.append(orders);D.append(dec)
      for win,m in [("all",np.ones(len(v),bool)),("early",v.date<"2024-01-01"),("late",v.date>="2024-01-01")]:
       if m.sum()>20:S.append(dict(**key,window=win,**src.stats(v[m],cap)))
     for p in P[1:]:
      aa,bb=paths["har_cal"],paths[p]
      for win,m in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:
       if m.sum()>20:K.append(dict(product=product,offset=off,capital=cap,stress=stress,window=win,control=p,**src.pair(aa[m],bb[m])))
  print(product,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);T=pd.concat(T,ignore_index=True);A=pd.DataFrame(A)
 assert exact==len(prior) and (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all()
 for n,z in [("daily",R),("orders",O),("decisions",D),("summary",S),("paired",K),("annual_training",T),("source_windows",A)]:z.to_csv(o/(n+".csv"),index=False)
 V=S.groupby(["product","capital","stress","window","policy"])[["net","annual","vol","target_error","dd","sharpe","fees","turnover","mean_equity","triggers"]].median().reset_index();V.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),actual_5min=True,prefix_mutation=True,prior547_exact_predictions=exact,years=len(T),feature_sha=h1,index_sha=h2,oracle_not_executable=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(A.to_string(index=False));print(V[(V.capital==50000)&(V.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
