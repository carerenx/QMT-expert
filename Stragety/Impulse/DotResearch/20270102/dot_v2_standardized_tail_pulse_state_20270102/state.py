"""Causal volatility-standardized cross-sectional tail imbalance from actual full market."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(root):
 A=np.load(root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();cl=A["close"];rf=A["preclose"];v=(A["trade"]==1)&(A["st"]==0)&np.isfinite(cl)&np.isfinite(rf)&(cl>0)&(rf>0)
 R=np.full(cl.shape,np.nan,np.float32);np.divide(cl,rf,out=R,where=v);np.log(R,out=R)
 src=root/"dot_v2_market_synchrony_warmup_source_20270102";M=sorted(json.loads((src/"build_source_manifest.json").read_text()),key=lambda x:x["date"])[-30:];H=[]
 for x in M:
  f=src/"raw"/(x["date"]+".csv");assert sha(f)==x["sha"];t=pd.read_csv(f,dtype={"code":str,"tradestatus":str,"isST":str}).set_index("code").reindex(C);a=pd.to_numeric(t.close,errors="coerce").to_numpy(float);b=pd.to_numeric(t.preclose,errors="coerce").to_numpy(float);g=t.tradestatus.eq("1").to_numpy()&t.isST.eq("0").to_numpy()&np.isfinite(a)&np.isfinite(b)&(a>0)&(b>0);z=np.full(len(C),np.nan,np.float32);np.divide(a,b,out=z,where=g);np.log(z,out=z);H.append(z)
 return np.concatenate([np.asarray(H),R],axis=0),[x["date"] for x in M]+D,C,M
def state(R,D,C):
 groups=np.array([int(hashlib.sha256(c.encode()).hexdigest()[:8],16)%5 for c in C]);rows=[]
 for j in range(20,len(D)):
  b=R[j-20:j];good=np.isfinite(b).all(0)&np.isfinite(R[j]);sd=np.full(len(C),np.nan);sd[good]=np.std(b[:,good],axis=0,ddof=1)
  good&=sd>1e-6;z=np.divide(R[j],sd,out=np.full(len(C),np.nan),where=good)
  for omit in (-1,0,1,2,3,4):
   g=good&(groups!=omit);n=int(g.sum());assert n>=100
   p=float((z[g]>=2).mean());m=float((z[g]<=-2).mean());rows.append(dict(date=D[j],omit=omit,n=n,up=p,down=m,imbalance=p-m,tail=p+m))
 Q=pd.DataFrame(rows);Q["imbalance5"]=Q.groupby("omit").imbalance.transform(lambda x:x.rolling(5,min_periods=5).mean());Q["state"]=np.where(Q.imbalance5.isna(),"unknown",np.where(Q.imbalance5>0,"up",np.where(Q.imbalance5<0,"down","flat")))
 return Q
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();R,D,C,M=build(a.root);Q=state(R,D,C);n=410;pd.testing.assert_frame_equal(Q[Q.date<D[n]].reset_index(drop=True),state(R[:n],D[:n],C),check_exact=True);Q.to_csv(a.out/"daily_state.csv",index=False);(a.out/"warmup_manifest.json").write_text(json.dumps(M,indent=2));(a.out/"state_proof.json").write_text(json.dumps(dict(rows=len(Q),known=int(Q.state.ne("unknown").sum()),source_sha=sha(a.out/"daily_state.csv"),prefix=True),indent=2));print(len(Q))
if __name__=="__main__":main()

