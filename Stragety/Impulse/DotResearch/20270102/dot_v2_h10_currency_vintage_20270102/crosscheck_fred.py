"""Crosscheck H10 archived official data against current FRED series; identify revisions, not overwrite."""
import argparse,json,hashlib,urllib.request,concurrent.futures
from pathlib import Path
import pandas as pd,numpy as np
SERIES={"cny":"DEXCHUS","broad":"DTWEXBGS","afe":"DTWEXAFEGS","eme":"DTWEXEMEGS","jpy":"DEXJPUS","krw":"DEXKOUS","twd":"DEXTAUS","eur":"DEXUSEU"}
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
 A=pd.read_csv(o/"first_release_conservative.csv").set_index("observation_date")
 def worker(x):
  k,series=x;url="https://fred.stlouisfed.org/graph/fredgraph.csv?id="+series+"&cosd=2019-09-01&coed=2026-12-25";f=o/(series+".csv")
  if not f.exists():
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=30) as r:f.write_bytes(r.read())
  d=pd.read_csv(f);d=d.set_index(d.columns[0]);v=pd.to_numeric(d[series],errors="coerce");return k,v,dict(url=url,sha=hashlib.sha256(f.read_bytes()).hexdigest())
 M={};T=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for k,v,meta in ex.map(worker,SERIES.items()):
   M[k]=meta;s=A[k];z=v.reindex(s.index);mask=s.notna()&z.notna();diff=(s-z).abs();equal=diff<=.000051
   T.append(dict(series=k,paired=int(mask.sum()),same=int((mask&equal).sum()),differences=int((mask&~equal).sum()),missing_mask_diff=int((s.isna()!=z.isna()).sum()),maxdiff=float(diff.max())))
   for dt in s.index[mask&~equal | (s.isna()!=z.isna())]:E.append(dict(series=k,date=dt,first_archive=s.loc[dt],current_fred=z.loc[dt],release=A.loc[dt,"release_date"]))
 pd.DataFrame(T).to_csv(o/"fred_crosscheck.csv",index=False);pd.DataFrame(E).to_csv(o/"fred_differences.csv",index=False);(o/"fred_manifest.json").write_text(json.dumps(M,indent=2));print(pd.DataFrame(T).to_string(index=False))
if __name__=="__main__":main()
