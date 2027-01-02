"""Study542 options-derived risk forecast vs price-only EWMA; no execution."""
from pathlib import Path
import argparse, hashlib,json,zipfile
import numpy as np,pandas as pd
MAP={"IO":"000300","HO":"000016","MO":"000852"}
TYP=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')])
P=("close60","ewma","atm_close","atm_settle","listed_close","blend_close","blend_settle")
def read(r):
 p=r/"dot_cffex_full_feature_20270102"/"full_features.csv";f=pd.read_csv(p,index_col="date")
 pr=json.loads((p.parent/"full_result.json").read_text(encoding="utf8"));assert len(f)==1697 and f.index.is_unique and f.index.is_monotonic_increasing
 for k,v in pr["feature_counts"].items():assert int(f[k].notna().sum())==v
 z=r/"dot_tdx_daily_20270102"/"hsjday.zip";D={}
 with zipfile.ZipFile(z) as zz:
  for name,c in MAP.items():
   b=zz.read("sh/lday/sh"+c+".day");a=np.frombuffer(b,TYP);i=pd.to_datetime(a["date"].astype(str),format="%Y%m%d").strftime("%Y-%m-%d")
   s=pd.Series(a["close"]/100,index=i);assert s.index.is_unique and s.index.is_monotonic_increasing
   D[name]=s.reindex(f.index);assert D[name].notna().all() and (D[name]>0).all()
 return f,D,hashlib.sha256(p.read_bytes()).hexdigest(),hashlib.sha256(z.read_bytes()).hexdigest()
def feat(s,f,product):
 l=np.log(s).diff()
 ew=np.sqrt(l.pow(2).ewm(alpha=.06,min_periods=60,adjust=False).mean()*244)
 cl=l.rolling(60,min_periods=60).std()*np.sqrt(244)
 def v(k):
  z=f[product+k].where(lambda x:(x>0)&(x<2))
  return z
 a=v("_close_0.02_atm30");b=v("_settle_0.02_atm30");c=v("_close_0.02_variance30")
 blend=np.sqrt((a.pow(2)+ew.pow(2))/2);bs=np.sqrt((b.pow(2)+ew.pow(2))/2)
 return pd.DataFrame(dict(close60=cl,ewma=ew,atm_close=a,atm_settle=b,listed_close=c,blend_close=blend,blend_settle=bs),index=s.index)
def pair(F,t,product):
 B=F.assign(target=t);common=B.notna().all(axis=1)&(B>0).all(axis=1)
 first=int(np.flatnonzero(common)[0]);B["blend_fallback"]=B.blend_close.fillna(B.ewma)
 # fixed first 20 consecutive market phases; report common-date accuracy and full-calendar fallback independently.
 rows=[];dec=[];counts=[]
 for sample,cols in [("common",P),("fallback",("ewma","blend_fallback"))]:
  valid=common if sample=="common" else B[["target","ewma","blend_fallback"]].notna().all(axis=1)
  for off in range(20):
   pos=np.arange(first+off,len(B),20);g=B.iloc[pos].loc[valid.iloc[pos]]
   for win,d in [("all",g),("early",g[g.index<"2024-01-01"]),("late",g[g.index>="2024-01-01"])]:
    if len(d)<5:continue
    ref=(np.log(d.ewma)-np.log(d.target))**2
    for p in cols:
     err=(np.log(d[p])-np.log(d.target))**2;v=(ref-err).to_numpy();n=len(v)
     rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n]
     rows.append(dict(product=product,sample=sample,offset=off,window=win,policy=p,n=n,msle=err.mean(),gain=v.mean(),calibration=(d[p]/d.target).median(),ci_lo=np.quantile(v[ix].mean(1),.025),trim3=np.sort(v)[:-3].mean()))
     dec.extend(dict(product=product,sample=sample,offset=off,window=win,policy=p,date=dt,forecast=x[p],target=x.target,iv_available=bool(np.isfinite(x.atm_close))) for dt,x in d.iterrows())
 counts.append(dict(product=product,first=str(B.index[first]),common=int(common.sum()),fallback=int(B.iloc[first:][["target","ewma"]].notna().all(axis=1).sum()),atm_close=int(F.atm_close.notna().sum()),close_settlement_overlap=int(F[["atm_close","atm_settle"]].notna().all(axis=1).sum()),median_abs_close_settle=float((F.atm_close-F.atm_settle).abs().median()),max_abs_close_settle=float((F.atm_close-F.atm_settle).abs().max())))
 return rows,dec,counts
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 f,d,h1,h2=read(a.root);R=[];D=[];C=[]
 for product,s in d.items():
  F=feat(s,f,product);cut=900;u=s.copy();u.iloc[cut:]*=2;v=f.copy();v.iloc[cut:]=np.nan
  pd.testing.assert_frame_equal(F.iloc[:cut],feat(u,v,product).iloc[:cut])
  tgt=np.log(s).diff().rolling(20,min_periods=20).std().shift(-20)*np.sqrt(244)
  r,b,c=pair(F,tgt,product);R+=r;D+=b;C+=c
 T=pd.DataFrame(R);E=pd.DataFrame(D);U=pd.DataFrame(C);T.to_csv(o/"phase_results.csv",index=False);E.to_csv(o/"decisions.csv",index=False);U.to_csv(o/"coverage.csv",index=False)
 S=[]
 for key,g in T.groupby(["product","sample","window","policy"]):
  S.append(dict(zip(["product","sample","window","policy"],key))|dict(n=int(g.n.sum()),phases=len(g),median_msle=g.msle.median(),median_gain=g.gain.median(),median_calibration=g.calibration.median(),positive=int((g.gain>0).sum()),ci_positive=int((g.ci_lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False)
 proof=dict(dates=len(f),index_products=len(d),phase_results=len(T),forecast_comparisons=len(E),feature_sha256=h1,index_zip_sha256=h2,source_162_counts_exact=True,prefix_mutation=True,forecast_not_trade=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(U.to_string(index=False));print(S[(S.window=="all")].round(5).to_string(index=False))
if __name__=="__main__":main()
