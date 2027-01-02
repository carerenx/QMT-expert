"""Restore early 2020 concentration state with fixed 279-day prior source."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_market_synchrony_warmup_source_20270102";M=json.loads((src/"build_source_manifest.json").read_text());assert len(M)==279;rows=[];n0=0
 for x in sorted(M,key=lambda x:x["date"]):
  f=src/"raw"/(x["date"]+".csv");assert sha(f)==x["sha"] and f.stat().st_size==x["bytes"]
  T=pd.read_csv(f,dtype={"code":str,"tradestatus":str,"isST":str});assert T.date.eq(x["date"]).all() and len(T)==x["rows"] and not T.code.duplicated().any();v=pd.to_numeric(T.amount,errors="coerce").to_numpy();g=np.array([int(hashlib.sha256(c.encode()).hexdigest()[:8],16)%5 for c in T.code]);good=T.tradestatus.eq("1").to_numpy()&T.isST.eq("0").to_numpy()&np.isfinite(v)&(v>0)
  for omit in (-1,0,1,2,3,4):
   w=v[good&(g!=omit)];k=int(np.ceil(len(w)*.10));assert len(w)>100
   rows.append(dict(date=x["date"],omit=omit,concentration=float(np.partition(w,len(w)-k)[-k:].sum()/w.sum()),n=len(w)))
  n0+=1
 before=pd.read_csv(r/"dot_v2_turnover_concentration_state_20270102"/"concentration.csv");T=pd.concat([pd.DataFrame(rows),before[["date","omit","concentration","n"]]],ignore_index=True).sort_values(["omit","date"]).reset_index(drop=True)
 T["five"]=T.groupby("omit").concentration.transform(lambda x:x.rolling(5,min_periods=5).mean());T["median"]=T.groupby("omit").five.transform(lambda x:x.shift(1).rolling(252,min_periods=252).median())
 T["state"]=np.where(T["median"].isna(),"unknown",np.where(T.five>=T["median"],"high","low"))
 X=T.merge(before,on=["date","omit"],suffixes=("_new","_old"),validate="one_to_one");known=X[X.state_old!="unknown"];assert known.state_new.eq(known.state_old).all() and np.allclose(known.median_new,known.median_old,rtol=1e-8)
 T.to_csv(o/"concentration_extended.csv",index=False);proof=dict(warmup=n0,known_exact=len(known),restored=int(((X.state_old=="unknown")&(X.state_new!="unknown")).sum()),source_manifest_sha=sha(src/"build_source_manifest.json"),state_sha=sha(o/"concentration_extended.csv"));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

