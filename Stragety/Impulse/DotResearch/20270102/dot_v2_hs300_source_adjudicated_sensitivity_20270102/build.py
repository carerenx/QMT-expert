"""Adjudicated alternative to frozen source signal, never claim exact original replication."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p):s=importlib.util.spec_from_file_location("source",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 prev=r/"dot_v2_original_hs300_jump_signal_recovery_20270102";M=pd.read_csv(prev/"matrix_manifest.csv");S=pd.read_csv(r/"dot_historical_constituent_target_freeze_20270102"/"observed_rank.csv",dtype={"code":str});S=S[(S.date=="2025-03-18")&(S.group=="hs300")];assert len(S)==5 and S.valid.all() and S["rank"].tolist()==[1,2,3,4,5]
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();vals={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py");reader=m.Sources(r,o,vals,D,C);rows=[];B={}
 try:
  for x in S.itertuples():
   sym=("sh." if x.code.startswith("6") else "sz.")+x.code;day=x.date
   a0=reader.day_aggregate(reader.native_day(sym,day));a1=reader.day_aggregate(reader.hf_day(sym,day));rg0,st0,_=reader.validate(sym,day,a0);rg1,st1,_=reader.validate(sym,day,a1)
   ok=bool(st0 and st1 and abs(a0[5,3]-x.actual5m_price)<=.0051 and abs(a1[5,3]-x.actual5m_price)<=.0051 and abs(a0[5,4]/max(a1[5,4],1)-1)<=.01 and a0[5,4]>0)
   ref=vals["preclose"][D.index(day),C.index(sym)];eligible=bool(ok and 3<a0[5,3]<90 and abs(a0[5,3]/ref-1)<.093)
   B[x.code]=a0 if eligible else None
   rows.append(dict(code=x.code,rank=x.rank,original_price=x.actual5m_price,original_volume=x.volume,native_price=a0[5,3] if a0 is not None else np.nan,native_volume=a0[5,4] if a0 is not None else np.nan,hf_price=a1[5,3] if a1 is not None else np.nan,hf_volume=a1[5,4] if a1 is not None else np.nan,native_strict=st0,hf_strict=st1,eligibility_same=eligible))
 finally:reader.close()
 pd.DataFrame(rows).to_csv(o/"signal_refreeze.csv",index=False);assert all(z is not None for z in B.values()),"fail closed"
 man=[]
 for e in M.itertuples():
  f=prev/e.file;assert sha(f)==e.sha
  with np.load(f) as z:x={k:z[k].copy() for k in z.files}
  assert list(x["codes"][1:])==S.code.tolist()
  for k,code in enumerate(S.code,1):
   x["bars"][0,:,k,:]=B[code];x["observed"][0,k]=True;x["quality"][0,k]=True;x["strict"][0,k]=True
  flag=x["quality"] if e.gate=="regular" else x["strict"];clean=bool((flag[:,1:]|~x["active"][:,1:]).all() and flag[:,0].all());x["quality"]=flag.copy();name=f"{e.gate}_adjudicated.npz";np.savez_compressed(o/name,**x)
  man.append(dict(gate=e.gate,clean=clean,unverified=int((~flag[:,1:]&x["active"][:,1:]).sum()),file=name,sha=sha(o/name)))
 pd.DataFrame(man).to_csv(o/"manifest.csv",index=False);(o/"freeze.json").write_text(json.dumps(dict(historical_date="2025-03-18",exact_original=False,original_seats_unchanged=True,signal_sha=sha(o/"signal_refreeze.csv"),manifest_sha=sha(o/"manifest.csv")),indent=2));print(pd.DataFrame(rows).to_string(index=False));print(pd.DataFrame(man).to_string(index=False))
if __name__=="__main__":main()

