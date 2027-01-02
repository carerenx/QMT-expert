"""Acquire only unknown required quote symbols, before outcome replay."""
from pathlib import Path
import argparse,json,hashlib,time,urllib.request,datetime,sys
import pandas as pd
REV="ba589a11534825044fe5a6b84838f50ba8d8d188";REPO="https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv";API="https://huggingface.co/api/datasets/neigezhu/china-a-share-1min-ohlcv"
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;Q=pd.read_csv(o/"blocked_groups.csv");Q=Q[Q.reason=="unknown_quote"];out=o/"extra_hf";out.mkdir(exist_ok=True);mf=out/"manifest.json";old=json.loads(mf.read_text()) if mf.exists() else [];known={x["symbol"] for x in old}
 syms=sorted(set(Q[Q.date<"2026-08-07"].blocked_symbol)-known)
 if syms:
    paths=["data/stock_1m/"+q[:2].upper()+"/"+q[3:]+".parquet" for q in syms];req=urllib.request.Request(API+"/paths-info/"+REV,data=json.dumps({"paths":paths,"expand":False}).encode(),headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req,timeout=50) as f:meta=json.loads(f.read())
    by={x["path"]:x for x in meta};sys.path.insert(0,str(r/"lib"));import pyarrow.parquet as pq
    for sym,path in zip(syms,paths):
      if path not in by:old.append(dict(symbol=sym,path=path,reason="metadata_absent"));continue
      m=by[path];f=out/(sym+".parquet")
      if not f.exists():
        with urllib.request.urlopen(urllib.request.Request(REPO+"/resolve/"+REV+"/"+path,headers={"User-Agent":"Mozilla/5.0"}),timeout=120) as resp:b=resp.read()
        assert len(b)==m["size"] and hashlib.sha256(b).hexdigest()==m["lfs"]["oid"];f.write_bytes(b);time.sleep(1.5)
      b=f.read_bytes();assert len(b)==m["size"] and hashlib.sha256(b).hexdigest()==m["lfs"]["oid"]
      old.append(dict(symbol=sym,path=path,revision=REV,bytes=len(b),raw_sha=hashlib.sha256(b).hexdigest()));mf.write_text(json.dumps(old,indent=2));print("HF",sym,len(b),flush=True)
    mf.write_text(json.dumps(old,indent=2))
 # Independent public actual THS source for late non-HF dates, single-day query.
 out=o/"extra_ths";out.mkdir(exist_ok=True);mf=out/"manifest.json";old=json.loads(mf.read_text()) if mf.exists() else [];keys={(x["symbol"],x["date"]) for x in old};zone=datetime.timezone(datetime.timedelta(hours=8));url="https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline"
 for x in Q[Q.date>="2026-08-07"][["blocked_symbol","date"]].drop_duplicates().itertuples(index=False):
    sym,date=x
    if (sym,date) in keys:continue
    code=sym[3:];market="17" if sym.startswith("sh.") else "33";start=datetime.datetime.fromisoformat(date).replace(tzinfo=zone);end=start+datetime.timedelta(days=1);body={"code_list":[{"codes":[code],"market":market}],"data_fields":["1","7","8","9","11","13","19"],"trade_class":"intraday","time_period":"min_1","trade_date":-1,"begin_time":int(start.timestamp()*1000),"end_time":int(end.timestamp()*1000)-1,"adjust_type":"actual"}
    f=out/f"{sym}_{date}.json"
    if not f.exists():
      req=urllib.request.Request(url,data=json.dumps(body).encode(),method="POST",headers={"User-Agent":"Mozilla/5.0","Content-Type":"application/json","Referer":"https://stock.10jqka.com.cn/"})
      with urllib.request.urlopen(req,timeout=40) as resp:b=resp.read()
      z=json.loads(b);assert z["status_code"]==0;f.write_bytes(b);time.sleep(1.5)
    b=f.read_bytes();z=json.loads(b);L=z.get("data",{}).get("quote_data",[]);v=L[0].get("value",[]) if L else []
    if v:assert str(L[0]["code"])==code and str(L[0]["market"])==market and L[0]["data_fields"]==body["data_fields"]
    old.append(dict(symbol=sym,date=date,rows=len(v),raw_sha=hashlib.sha256(b).hexdigest(),file=f.name));mf.write_text(json.dumps(old,indent=2));print("THS",sym,date,len(v),flush=True)
if __name__=="__main__":main()
