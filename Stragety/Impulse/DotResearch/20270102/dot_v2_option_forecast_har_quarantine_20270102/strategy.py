"""Study547: source quarantine audit and stronger matured-label HAR benchmark."""
from pathlib import Path
import argparse,importlib.util,json,hashlib
import numpy as np,pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def fit(tr,te,cols):
 X=np.log(tr[cols].to_numpy(float));Y=np.log(tr.target.to_numpy());mu=X.mean(0);sd=X.std(0);sd[sd<1e-8]=1
 A=np.c_[np.ones(len(X)),(X-mu)/sd];ridge=np.diag(np.r_[0.,np.ones(A.shape[1]-1)]);beta=np.linalg.solve(A.T@A+ridge,A.T@Y)
 def pred(d):return np.exp(np.c_[np.ones(len(d)),(np.log(d[cols].to_numpy(float))-mu)/sd]@beta)
 scale=float(np.mean(tr.target.to_numpy()/pred(tr)));return pred(te),scale
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);q=p.parse_args();r=q.root;o=q.out
 base=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py");f,d,h1,h2=base.read(r)
 qp=r/"dot_cffex_conflict_audit_20270102"/"features_quarantined.csv";fq=pd.read_csv(qp,index_col="date");assert f.index.equals(fq.index)
 official=pd.read_csv(r/"dot_cffex_spot_index_source_20270102"/"spot_daily.csv",dtype={"index":str})
 audit=[];R=[];CAL=[];PRED=[]
 for prod,s in d.items():
  a=base.feat(s,f,prod);b=base.feat(s,fq,prod)
  valid=a.ewma.notna()
  # All prior forecast-based decisions begin after price minimum warmup; confirm exact eligible feature equality.
  pd.testing.assert_frame_equal(a.loc[valid],b.loc[valid],check_exact=True)
  changed=(a.notna()!=b.notna()).any(axis=1)
  s0=official[official["index"]==base.MAP[prod]].set_index("date").close.reindex(s.index)
  assert s0.notna().all();delta=(s-s0).abs();audit.append(dict(product=prod,source_usable_rows=int(valid.sum()),usable_exact=True,excluded_changed_dates=";".join(a.index[changed]),official_overlap=len(s),official_max_abs=float(delta.max()),official_within_cent=int((delta<=.011).sum())))
  # Match 542 target, not the calendar variance target of earlier 168. Annual walk-forward labels fully matured.
  lr=np.log(s).diff();Z=pd.DataFrame(index=s.index)
  for w in (5,20,60):Z["rv"+str(w)]=lr.pow(2).rolling(w).mean()*244
  Z["target"]=lr.rolling(20,min_periods=20).var().shift(-20)*244
  Z["label_end"]=pd.Series(Z.index,index=Z.index).shift(-20)
  Z["iv"]=b.atm_close.pow(2);Z["ewma"]=b.ewma.pow(2);Z["blend"]=b.blend_close.fillna(b.ewma).pow(2)
  cols=["rv5","rv20","rv60"];ok=Z[cols+["target","ewma","blend"]].notna().all(1)&(Z[cols+["target","ewma","blend"]]>0).all(1)
  for year in range(2022,2027):
   cutoff=str(year)+"-01-01";tr=Z[ok&(Z.index<cutoff)&(Z.label_end<cutoff)];te=Z[ok&(Z.index>=cutoff)&(Z.index<str(year+1)+"-01-01")]
   # Option-matched train needs ≥150 IV rows; all test rows from product's first IV date.
   trm=tr[tr.iv.notna()&(tr.iv>0)];t0=te[te.iv.notna()&(te.iv>0)]
   if len(tr)<150 or len(trm)<150 or len(t0)<20:continue
   assert tr.label_end.max()<cutoff and trm.label_end.max()<cutoff
   e=te.copy();h,c=fit(tr,e,cols);hm,cm=fit(trm,e,cols)
   hh,ch=fit(trm,t0,cols+["iv"]);iv_scale=float((trm.target/trm.iv).mean())
   p0=pd.Series(h,index=e.index);p1=pd.Series(hm,index=e.index);combo=p1*cm
   combo.loc[t0.index]=hh*ch
   mix=p0*c;mix.loc[t0.index]=.5*mix.loc[t0.index]+.5*t0.iv*iv_scale
   CAL.append(dict(product=prod,year=year,train=len(tr),train_option=len(trm),test=len(e),test_option=len(t0),last_label=tr.label_end.max(),last_option_label=trm.label_end.max(),har_scale=c,matched_scale=cm,har_iv_scale=ch,iv_scale=iv_scale))
   pred={"ewma":e.ewma,"fixed_blend":e.blend,"har_plain":p0,"har_cal":p0*c,"har_matched":p1*cm,"har_iv_fallback":combo,"har_iv_fixed50":mix}
   for name,v in pred.items():
    for dt,y in e.target.items():PRED.append(dict(product=prod,year=year,date=dt,policy=name,target=y,pred=float(v.loc[dt]),iv_available=bool(np.isfinite(e.iv.loc[dt]))))
 P=pd.DataFrame(PRED);C=pd.DataFrame(CAL);U=pd.DataFrame(audit)
 assert len(P)>0
 for (prod,year),g in P.groupby(["product","year"]):
  assert g.groupby("policy").size().nunique()==1
 # Full-calendar fallback and common-date subsets, same actual targets each policy.
 for prod,g0 in P.groupby("product"):
  for sample,g in [("fallback",g0),("common",g0[g0.iv_available])]:
   for window,h in [("all",g),("early",g[g.year<2024]),("late",g[g.year>=2024])]:
    if not len(h):continue
    X=h.pivot(index="date",columns="policy",values="pred");y=h.groupby("date").target.first().reindex(X.index).to_numpy()
    assert np.isfinite(X.to_numpy()).all()
    # Log variance scale /4 equals squared log volatility loss.
    ref=(np.log(y)-np.log(X.har_cal.to_numpy()))**2/4
    for pol in X:
     pp=X[pol].to_numpy();err=(np.log(y)-np.log(pp))**2/4;v=ref-err;ql=y/pp-np.log(y/pp)-1;n=len(v)
     rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/60))))[:,:,None]+np.arange(60))%n).reshape(3000,-1)[:,:n]
     # Calendar monthly blocks diagnostic for highly overlapping daily outcomes; remove top3 calendar months.
     z=pd.Series(v,index=X.index).groupby(X.index.str[:7]).sum().to_numpy();m=len(z)
     R.append(dict(product=prod,sample=sample,window=window,policy=pol,n=n,msle=err.mean(),qlike=ql.mean(),gain_vs_har= v.mean(),ci_lo=np.quantile(v[ix].mean(1),.025),ci_hi=np.quantile(v[ix].mean(1),.975),trim3_month=sum(np.sort(z)[:-min(3,m)]),calibration=np.median(np.sqrt(pp/y))))
 T=pd.DataFrame(R);T.to_csv(o/"summary.csv",index=False);P.to_csv(o/"predictions_local.csv",index=False);C.to_csv(o/"annual_training.csv",index=False);U.to_csv(o/"quarantine_audit.csv",index=False)
 proof=dict(source_dates=len(f),prior_usable_forecasts_exact=True,quarantine_sha=hashlib.sha256(qp.read_bytes()).hexdigest(),feature_sha=h1,index_sha=h2,predictions=len(P),training_runs=len(C),all_labels_mature=True,forecast_not_trade=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(U.to_string(index=False));print(T[(T["sample"]=="fallback")&(T.window=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()
