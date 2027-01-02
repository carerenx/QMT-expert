"""Acquire public historical index data locally; do not redistribute vendor raw levels."""
import argparse,hashlib,json,time
from pathlib import Path
import urllib.request,pandas as pd
URLS={
"dgs2_fred":"https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2&cosd=2019-01-01&coed=2026-12-31",
"dgs10_fred":"https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=2019-01-01&coed=2026-12-31",
"treasury_archive":"https://home.treasury.gov/system/files/276/yield-curve-rates-1990-2024.csv"
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;o.mkdir(exist_ok=True,parents=True)
 results=[]
 for name,url in URLS.items():
  record=dict(name=name,url=url)
  try:
   r=urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=18);data=r.read()
   assert b"," in data[:200] and not data.lstrip().startswith(b"<"), data[:100]
   (o/(name+".csv")).write_bytes(data);v=pd.read_csv(o/(name+".csv"))
   assert len(v)>100, str(v.head())
   record.update(status=r.status,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),rows=len(v),columns=list(v),first=str(v.iloc[0,0]),last=str(v.iloc[-1,0]))
  except Exception as e:record["error"]=str(e)
  results.append(record);print(record,flush=True)
 (o/"sources.json").write_text(json.dumps(results,indent=2))
if __name__=="__main__":main()
