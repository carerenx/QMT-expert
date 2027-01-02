"""PIT cross-sectional intraday versus overnight dispersion state."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cohorts(c):return np.asarray([int(hashlib.sha256(x.encode()).hexdigest()[:8],16)%5 for x in c])
def row(date,gap,day,good,c):
 rows=[]
 for omit in (-1,0,1,2,3,4):
  ok=good&(c!=omit);a=gap[ok];b=day[ok]
  if len(a)<100:continue
  g=np.diff(np.percentile(a,[25,75]))[0];d=np.diff(np.percentile(b,[25,75]))[0]
  rows.append(dict(date=date,omit=omit,n=len(a),gap_iqr=g,day_iqr=d,ratio=np.log(max(d,1e-6)/max(g,1e-6))))
 return rows
def finish(rows):
 Q=pd.DataFrame(rows).sort_values(["omit","date"]).reset_index(drop=True)
 Q["ratio20"]=Q.groupby("omit").ratio.transform(lambda v:v.rolling(20,min_periods=20).mean())
 Q["median"]=Q.groupby("omit").ratio20.transform(lambda v:v.shift(1).rolling(252,min_periods=252).median())
 Q["state"]=np.where(Q["median"].isna(),"unknown",np.where(Q.ratio20>=Q["median"],"high","low"))
 return Q
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_market_synchrony_warmup_source_20270102";M=json.loads((src/"build_source_manifest.json").read_text());assert len(M)==279
 rows=[]
 for x in sorted(M,key=lambda x:x["date"]):
  f=src/"raw"/(x["date"]+".csv");assert sha(f)==x["sha"] and f.stat().st_size==x["bytes"]
  t=pd.read_csv(f,dtype={"code":str,"tradestatus":str,"isST":str});assert len(t)==x["rows"] and t.date.eq(x["date"]).all()
  op,cl,rf=[pd.to_numeric(t[k],errors="coerce").to_numpy(float) for k in ("open","close","preclose")]
  valid=t.tradestatus.eq("1").to_numpy()&t.isST.eq("0").to_numpy()&np.isfinite(op)&np.isfinite(cl)&np.isfinite(rf)&(op>0)&(cl>0)&(rf>0)
  with np.errstate(invalid="ignore",divide="ignore"):rows.extend(row(x["date"],np.log(op/rf),np.log(cl/op),valid,cohorts(t.code)))
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();g=cohorts(C);op=A["open"];cl=A["close"];ref=A["preclose"];good=(A["trade"]==1)&(A["st"]==0)&np.isfinite(op)&np.isfinite(cl)&np.isfinite(ref)&(op>0)&(cl>0)&(ref>0)
 for j,date in enumerate(D):
  with np.errstate(invalid="ignore",divide="ignore"):rows.extend(row(date,np.log(op[j]/ref[j]),np.log(cl[j]/op[j]),good[j],g))
 Q=finish(rows);cut=D[520];pd.testing.assert_frame_equal(Q[Q.date<cut].reset_index(drop=True),finish([x for x in rows if x["date"]<cut]),check_exact=True)
 Q.to_csv(o/"states.csv",index=False);proof=dict(rows=len(Q),known=int(Q.state.ne("unknown").sum()),warmup=279,source_sha=sha(src/"build_source_manifest.json"),prefix=True,state_sha=sha(o/"states.csv"));(o/"state_proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

