"""Coverage-only, pinned stock 1m archive download for predeclared candidate prefix."""
from pathlib import Path
import argparse,json,hashlib,time,urllib.request,concurrent.futures,http.client
import pandas as pd
REV="ba589a11534825044fe5a6b84838f50ba8d8d188";REPO="https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv";API="https://huggingface.co/api/datasets/neigezhu/china-a-share-1min-ohlcv"
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--candidates",default="probe_missing.csv");a=p.parse_args();r=a.root;o=a.out;Q=pd.read_csv(o/a.candidates);out=o/"extra_hf";out.mkdir(exist_ok=True);mf=out/"manifest.json";M=json.loads(mf.read_text()) if mf.exists() else [];known={x["symbol"] for x in M if "raw_sha" in x}
 for d in (r/"dot_v2_residual_dip_extra_hf_20270102",r/"dot_v2_residual_dip_extra_hf_stage2_20270102",r/"dot_v2_pulse_affordable_rank_selection_20270102"/"extra_hf",r/"dot_v2_novel_mid_jump_affordable_20270102"/"extra_hf",r/"dot_v2_novel_large_jump_etf_validation_20270102"/"extra_hf",r/"dot_v2_recent_cross_jump_coverage_20270102"/"extra_hf"):
  f=d/"manifest.json"
  if f.exists():known.update(x["symbol"] for x in json.loads(f.read_text()) if "raw_sha" in x)
 syms=sorted(set(Q[Q.date<"2026-08-07"].blocked_symbol)-known);paths=["data/stock_1m/"+q[:2].upper()+"/"+q[3:]+".parquet" for q in syms]
 if not paths:print("no additional files");return
 req=urllib.request.Request(API+"/paths-info/"+REV,data=json.dumps({"paths":paths,"expand":False}).encode(),headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0"})
 with urllib.request.urlopen(req,timeout=60) as resp:meta=json.loads(resp.read())
 by={x["path"]:x for x in meta}
 (o/"prefetch_plan.json").write_text(json.dumps(dict(candidate_file=a.candidates,candidate_sha=hashlib.sha256((o/a.candidates).read_bytes()).hexdigest(),symbols=syms,revision=REV),indent=2))
 def get(pair):
  sym,path=pair
  if path not in by:return dict(symbol=sym,path=path,reason="metadata_absent")
  m=by[path];f=out/(sym+".parquet");expect=m["lfs"]["oid"]
  for attempt in range(2):
   try:
    if f.exists():b=f.read_bytes()
    else:
     with urllib.request.urlopen(urllib.request.Request(REPO+"/resolve/"+REV+"/"+path,headers={"User-Agent":"Mozilla/5.0"}),timeout=120) as resp:b=resp.read()
    assert len(b)==m["size"] and hashlib.sha256(b).hexdigest()==expect
    if not f.exists():
     temp=f.with_suffix(".partial");temp.write_bytes(b);temp.replace(f)
    time.sleep(1.5);return dict(symbol=sym,path=path,revision=REV,bytes=len(b),raw_sha=expect)
   except Exception as e:
    if attempt: return dict(symbol=sym,path=path,reason=type(e).__name__,detail=str(e)[:200])
    time.sleep(3)
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  for res in pool.map(get,zip(syms,paths)):
   M=[x for x in M if x["symbol"]!=res["symbol"]]+[res];mf.write_text(json.dumps(M,indent=2));print(res["symbol"],res.get("bytes",res.get("reason")),flush=True)
 print("done",sum("raw_sha" in x for x in M))
if __name__=="__main__":main()


