from pathlib import Path
import argparse,hashlib,json,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;V=pd.read_csv(o/"monthly_vintages.csv");D=pd.read_csv(o/"source_candidates.csv");assert len(V)==84 and V.month.tolist()==pd.period_range("2019-12","2026-11",freq="M").astype(str).tolist() and V.available_date.is_monotonic_increasing
 for z in D.itertuples():assert hashlib.sha256((o/"raw"/z.raw_file).read_bytes()).hexdigest()==z.sha256
 for month,g in D.groupby("month"):
  assert g[["m1_yoy","m2_yoy"]].drop_duplicates().shape[0]==1;z=V[V.month==month].iloc[0];assert z.m1_yoy==g.m1_yoy.iloc[0] and z.m2_yoy==g.m2_yoy.iloc[0] and z.available_date==g.available_date.min()
 proof=dict(months=len(V),pages=len(D),multi_page_months=int((V.verified_mirrors>1).sum()),single_page_months=int((V.verified_mirrors==1).sum()),extra_exact_value_pairs=2*(len(D)-len(V)),available_date_conservative_mirror=True,vintage_sha=hashlib.sha256((o/"monthly_vintages.csv").read_bytes()).hexdigest())
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()
