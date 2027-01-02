from pathlib import Path
import argparse,pandas as pd,json,hashlib
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 A=pd.read_csv(o/"interpretation_vintages.csv");B=pd.read_csv(o/"direct_vintages.csv");assert len(A)==61 and len(B)==35 and A.month.tolist()==pd.period_range("2014-12","2019-12",freq="M").astype(str).tolist()
 for z in A.itertuples():assert hashlib.sha256((o/"raw"/z.raw_file).read_bytes()).hexdigest()==z.sha256
 C=A.merge(B,on="month",suffixes=("_interp","_direct"));assert len(C)==35 and (C.mom_interp==C.mom_direct).all() and (C.yoy_interp==C.yoy_direct).all() and (C.release_date_interp==C.release_date_direct).all()
 V=A[["month","release_date","mom","yoy","url","sha256"]].rename(columns={"mom":"ppi_mom","yoy":"ppi_yoy","url":"interpretation_url","sha256":"interpretation_sha"});V=V.merge(B[["month","url","sha256"]].rename(columns={"url":"direct_url","sha256":"direct_sha"}),on="month",how="left");V.to_csv(o/"monthly_vintages.csv",index=False)
 (o/"proof.json").write_text(json.dumps(dict(months=len(V),direct_crosscheck=len(C),exact_numeric_pairs=2*len(C),exact_dates=len(C),single_original_interpretation=len(V)-len(C),vintage_sha=hashlib.sha256((o/"monthly_vintages.csv").read_bytes()).hexdigest()),indent=2));print("61 original publication months, 35 direct crosschecks, 70 values exact")
if __name__=="__main__":main()
