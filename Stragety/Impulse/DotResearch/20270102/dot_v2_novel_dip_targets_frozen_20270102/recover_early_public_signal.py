"""Targeted late signal source acquisition, no holdings or returns."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 Q=pd.read_csv(o/"probe_missing.csv");Q=Q[Q.date<"2026-08-07"][["date","blocked_symbol"]].drop_duplicates()
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();vals={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 s=importlib.util.spec_from_file_location("source",r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);reader=m.Sources(r,o,vals,D,C);rows=[]
 try:
  for e in Q.itertuples():
   b=reader.day_aggregate(reader.public_day(e.blocked_symbol,e.date));reg,strict,why=reader.validate(e.blocked_symbol,e.date,b);rows.append(dict(date=e.date,symbol=e.blocked_symbol,regular=reg,strict=strict,reason=why))
 finally:reader.close()
 pd.DataFrame(rows).to_csv(o/"early_public_signal_coverage.csv",index=False);print(pd.DataFrame(rows).to_string(index=False))
if __name__=="__main__":main()


