"""Fetch older US Treasury official H15 closes, disjoint from 2020+ evaluation."""
from pathlib import Path
import argparse,hashlib,json,urllib.request
import pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 urls={k:f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd=2014-01-01&coed=2020-01-03" for k,series in [("dgs2_older","DGS2"),("dgs10_older","DGS10")]}
 proof=[]
 for key,url in urls.items():
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=20) as r:b=r.read()
  path=a.out/(key+".csv");path.write_bytes(b);z=pd.read_csv(path);assert len(z)>1300 and "observation_date" in z.columns
  proof.append(dict(key=key,url=url,rows=len(z),sha256=hashlib.sha256(b).hexdigest(),first=str(z.iloc[0,0]),last=str(z.iloc[-1,0])))
 (a.out/"sources.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

