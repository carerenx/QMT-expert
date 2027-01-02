"""Verify originally frozen HS300 signal observations on a new source, no return selection."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p):
 s=importlib.util.spec_from_file_location("verify",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 source=r/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv");e=M[(M.date=="2025-03-18")&(M.group=="hs300")].iloc[0];f=source/"matrices"/e.file;assert sha(f)==e.sha
 with np.load(f) as z:base={k:z[k].copy() for k in z.files}
 R=pd.read_csv(r/"dot_historical_constituent_target_freeze_20270102"/"observed_rank.csv",dtype={"code":str});R=R[(R.date==e.date)&(R.group==e.group)&R.valid].set_index("code")
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();vals={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py");reader=m.Sources(r,o,vals,D,C);audit=[];man=[];cache={}
 try:
  for gate in ("regular","strict"):
   x={k:v.copy() for k,v in base.items()};flag=x["quality"] if gate=="regular" else x["strict"];selected=0
   for i,day in enumerate(x["dates"].tolist()):
    for k,code in enumerate(x["codes"][1:].tolist(),1):
     if not x["active"][i,k] or flag[i,k]:continue
     sym=("sh." if code.startswith("6") else "sz.")+code;key=(sym,day)
     if key not in cache:
      cand=[]
      for name,fn in [("native",reader.native_day),("HF",reader.hf_day),("cached",reader.old_day)]:
       b=reader.day_aggregate(fn(sym,day));cand.append((name,b))
      # Only request a public day if no known local candidate satisfies full strict and frozen signal guard.
      def valid0(b):
       rg,ss,why=reader.validate(sym,day,b)
       sig=True if i else bool(b is not None and abs(b[5,3]-R.loc[code,"actual5m_price"])<=.0051 and abs(b[5,4]/max(R.loc[code,"volume"],1)-1)<=.01)
       return rg,ss,sig,why
      if not any(valid0(b)[1] and valid0(b)[2] for _,b in cand):
       try:cand.append(("public",reader.day_aggregate(reader.public_day(sym,day))))
       except Exception as er:audit.append(dict(gate=gate,day=day,code=code,source="public_error",reason=str(er)[:150],selected=False))
      cache[key]=[(name,b,valid0(b)) for name,b in cand]
     choices=[]
     for name,b,(rg,ss,sg,why) in cache[key]:
      vw=np.divide(b[:,5],b[:,4],out=np.full(48,np.nan),where=b[:,4]>0) if b is not None else np.full(48,np.nan)
      strict_vwap=bool(b is not None and not ((b[:,4]>0)&((vw<b[:,2]-.011)|(vw>b[:,1]+.011))).any())
      good=rg and sg and (gate=="regular" or (ss and strict_vwap))
      if good:choices.append((name,b,ss))
      audit.append(dict(gate=gate,day=day,code=code,source=name,regular=rg,strict=ss,strict_vwap=strict_vwap,signal_match=sg,reason=why,signal_price=b[5,3] if b is not None and i==0 else np.nan,signal_volume=b[5,4] if b is not None and i==0 else np.nan,selected=False))
     if choices:
      name,b,ss=choices[0];x["bars"][i,:,k,:]=b;x["observed"][i,k]=True;x["quality"][i,k]=True;x["strict"][i,k]=ss;flag[i,k]=True;selected+=1
      for v in reversed(audit):
       if v["gate"]==gate and v["day"]==day and v["code"]==code and v["source"]==name:v["selected"]=True;break
   clean=bool((flag[:,1:]|~x["active"][:,1:]).all() and flag[:,0].all());name=f"{gate}_2025-03-18_hs300.npz";x["quality"]=flag.copy();np.savez_compressed(o/name,**x);man.append(dict(gate=gate,clean=clean,selected=selected,unverified=int((~flag[:,1:]&x["active"][:,1:]).sum()),file=name,sha=sha(o/name)))
 finally:reader.close()
 pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(man).to_csv(o/"matrix_manifest.csv",index=False);print(pd.DataFrame(man).to_string(index=False));print(pd.DataFrame(audit)[(pd.DataFrame(audit).day=="2025-03-18")].to_string(index=False))
if __name__=="__main__":main()


