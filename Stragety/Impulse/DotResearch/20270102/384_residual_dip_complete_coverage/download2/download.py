"""Targeted independent actual 1m source acquisition for unresolved ranks/windows.
Pinned public HF dataset revision; exact metadata+LFS SHA checks.
No source bypass, no quote reconstruction."""
import argparse,json,hashlib,urllib.request,time
from pathlib import Path
import pandas as pd, numpy as np, sys
REPO="https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv"
API="https://huggingface.co/api/datasets/neigezhu/china-a-share-1min-ohlcv"
REV="ba589a11534825044fe5a6b84838f50ba8d8d188"
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 out=a.out;out.mkdir(exist_ok=True,parents=True)
 source=a.root/"dot_v2_residual_dip_actual_extra_source_20270102"
 sm=pd.read_csv(source/"signal_manifest.csv",dtype={"symbol":str})
 b=sm[sm.reason.str.startswith("unverified") & (sm.date<"2026-08-07")]
 w=pd.read_csv(source/"daily_coverage.csv",dtype={"code":str})
 c=w[(w.active)&(~w.regular)&w.source.str.contains("daily_conflict")&(w.day<"2026-08-07")]
 # Recover only observed causes of data noncoverage, never select from returns.
 symbols=sorted(set(b.symbol)|set(c.code))
 paths=["data/stock_1m/"+s[:2].upper()+"/"+s[3:]+".parquet" for s in symbols]
 payload=json.dumps({"paths":paths,"expand":False}).encode()
 req=urllib.request.Request(API+"/paths-info/"+REV,data=payload,headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0"})
 with urllib.request.urlopen(req,timeout=50) as r:metadata=json.loads(r.read())
 assert isinstance(metadata,list);by={x["path"]:x for x in metadata}
 (out/"metadata.json").write_text(json.dumps(metadata,indent=2))
 manifests=[];sys.path.insert(0,str(a.root/"lib"));import pyarrow.parquet as pq
 for sym,path in zip(symbols,paths):
    if path not in by:
        manifests.append(dict(symbol=sym,path=path,reason="metadata_absent"));continue
    m=by[path];assert m["type"]=="file" and m.get("lfs",{}).get("oid")
    raw=out/(sym+".parquet")
    if not raw.exists():
        url=REPO+"/resolve/"+REV+"/"+path
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=120) as r:data=r.read()
        assert len(data)==m["size"] and hashlib.sha256(data).hexdigest()==m["lfs"]["oid"]
        raw.write_bytes(data);time.sleep(1.5)
    data=raw.read_bytes();assert len(data)==m["size"] and hashlib.sha256(data).hexdigest()==m["lfs"]["oid"]
    wanted=set(b[b.symbol==sym].date)|set(c[c.code==sym].day)
    q=pq.read_table(raw,columns=["timestamp","open","high","low","close","volume","turnover"]).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d");v=q[q.date.isin(wanted)]
    window=out/(sym+"_window.csv");v.to_csv(window,index=False)
    manifests.append(dict(symbol=sym,path=path,revision=REV,bytes=len(data),raw_sha=hashlib.sha256(data).hexdigest(),wanted_dates=sorted(wanted),actual_dates=sorted(v.date.unique()),rows=len(v),window_sha=hashlib.sha256(window.read_bytes()).hexdigest()))
    print(sym,len(v),len(data),flush=True)
    (out/"manifest.json").write_text(json.dumps(manifests,indent=2))
 (out/"manifest.json").write_text(json.dumps(manifests,indent=2))
if __name__=="__main__":main()



