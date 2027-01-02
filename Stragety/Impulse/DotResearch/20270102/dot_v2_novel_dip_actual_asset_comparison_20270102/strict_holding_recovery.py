"""Targeted holding-only strict source check; no frozen signal changes."""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 M=pd.read_csv(o/"matrix_manifest.csv");C0=pd.read_csv(o/"daily_coverage.csv");x=C0[(C0.event=="2020-03-17")&~C0.strict];assert len(x)==5 and not x.event.eq(x.day).any()
 v=M[M.date=="2020-03-17"].iloc[0];f=o/"matrices"/v.file;assert sha(f)==v.sha
 with np.load(f) as z:A0={k:z[k].copy() for k in z.files}
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();B={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")};s=importlib.util.spec_from_file_location("source",r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);reader=m.Sources(r,o,B,D,C);rows=[]
 try:
  for e in x.itertuples():
   b=reader.day_aggregate(reader.public_day(e.code,e.day));rg,ss,why=reader.validate(e.code,e.day,b)
   if ss:
    i=A0["dates"].tolist().index(e.day);j=A0["codes"].tolist().index(e.code[3:]);A0["bars"][i,:,j,:]=b;A0["strict"][i,j]=True;A0["quality"][i,j]=True;A0["observed"][i,j]=True;C0.loc[(C0.event==e.event)&(C0.code==e.code)&(C0.day==e.day),["strict","source"]]=[True,"public_strict_recovery"]
   rows.append(dict(event=e.event,code=e.code,day=e.day,regular=rg,strict=ss,reason=why))
 finally:reader.close()
 pd.DataFrame(rows).to_csv(o/"strict_holding_recovery.csv",index=False);print(pd.DataFrame(rows).to_string(index=False))
 if any(x["strict"] for x in rows):
  import shutil
  shutil.copyfile(f,o/"2020-03-17_before_strict_recovery.npz");np.savez_compressed(f,**A0);good=bool((A0["strict"][:,1:]|~A0["active"][:,1:]).all() and A0["strict"][0,0]);M.loc[M.date=="2020-03-17",["strict_clean","sha"]]=[good,sha(f)];M.to_csv(o/"matrix_manifest.csv",index=False);C0.to_csv(o/"daily_coverage.csv",index=False)
 print("strict groups",M.strict_clean.sum())
if __name__=="__main__":main()

