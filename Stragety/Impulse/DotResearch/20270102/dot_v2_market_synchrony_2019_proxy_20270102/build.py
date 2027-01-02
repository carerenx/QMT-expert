"""Build causal synchronization states with a contiguous independently verified
historical warmup, retaining stocks no longer in the current universe."""
import argparse,json,hashlib,importlib.util
from pathlib import Path
import numpy as np,pandas as pd

def mod(path):
 s=importlib.util.spec_from_file_location("study385",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--source",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=a.source
 manifest=src/"source_manifest.json";assert manifest.exists()
 manifest_bytes=manifest.read_bytes();M=json.loads(manifest_bytes);(o/"build_source_manifest.json").write_bytes(manifest_bytes);cal=json.loads((src/"calendar.json").read_text())["dates"];by={x["date"]:x for x in M};old=[]
 for d in reversed(cal):
    if d not in by:break
    old.append(d)
 old.reverse();assert len(old)>=272,("need >=272 contiguous pre-2020 dates",len(old))
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();tables=[];extra=set()
 for d in old:
    f=src/"raw"/(d+".csv");z=by[d];assert f.stat().st_size==z["bytes"] and hashlib.sha256(f.read_bytes()).hexdigest()==z["sha"]
    t=pd.read_csv(f,dtype={"code":str,"tradestatus":str,"isST":str});assert len(t)==z["rows"] and t.date.eq(d).all() and not t.code.duplicated().any();extra.update(t.code);tables.append(t[["code","close","preclose","tradestatus","isST"]])
 codes=C+sorted(extra-set(C));ci={c:k for k,c in enumerate(codes)};Z=np.full((len(old)+len(D),len(codes)),np.nan,np.float32)
 for j,t in enumerate(tables):
    cl=pd.to_numeric(t.close,errors="coerce").to_numpy(np.float32);ref=pd.to_numeric(t.preclose,errors="coerce").to_numpy(np.float32);v=t.tradestatus.eq("1").to_numpy()&t.isST.eq("0").to_numpy()&np.isfinite(cl)&np.isfinite(ref)&(cl>0)&(ref>0)
    Z[j,t.code.map(ci).to_numpy()[v]]=np.log(cl[v]/ref[v])
 cl=A["close"];ref=A["preclose"];v=(A["trade"]==1)&(A["st"]==0)&np.isfinite(cl)&np.isfinite(ref)&(cl>0)&(ref>0);raw=np.full(cl.shape,np.nan,dtype=np.float32);np.divide(cl,ref,out=raw,where=v);np.log(raw,out=raw);Z[len(old):,:len(C)]=raw
 group=np.array([int(hashlib.sha256(c.encode()).hexdigest()[:8],16)%5 for c in codes]);m=mod(r/"dot_v2_market_synchrony_state_20270102"/"strategy.py");Q=m.synchrony(Z,group,old+D)
 before=pd.read_csv(r/"dot_v2_market_synchrony_state_20270102"/"synchrony_daily.csv");X=before.merge(Q,on=["date","omit"],suffixes=("_old","_new"),validate="one_to_one")
 # All already-known state measurements must agree exactly, prior-date warmup may fill only unknown classifications.
 assert (X.n_old==X.n_new).all() and np.allclose(X.sync_old,X.sync_new,atol=1e-7,rtol=1e-6,equal_nan=True)
 prev=X[X.state_old!="unknown"];assert (prev.state_old==prev.state_new).all() and np.allclose(prev.median_old,prev.median_new,atol=1e-7,rtol=1e-6)
 Q.to_csv(o/"synchrony_extended.csv",index=False)
 proof=dict(old_dates=len(old),old_first=old[0],old_last=old[-1],current_codes=len(C),union_codes=len(codes),historic_only=len(codes)-len(C),known_state_invariant=len(prev),recovered_2020_state=int(((X.state_old=="unknown")&(X.state_new!="unknown")).sum()),source_manifest_sha=hashlib.sha256(manifest_bytes).hexdigest(),state_sha=hashlib.sha256((o/"synchrony_extended.csv").read_bytes()).hexdigest())
 (o/"build_proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

