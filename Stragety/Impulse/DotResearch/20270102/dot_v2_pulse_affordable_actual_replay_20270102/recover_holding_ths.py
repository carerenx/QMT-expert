"""Acquire only frozen holdings' missing late-date real minute windows."""
from pathlib import Path
import argparse,json,hashlib,datetime,time,urllib.request
import pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;Q=pd.read_csv(o/"daily_coverage.csv",dtype={"code":str});Q=Q[Q.active&~Q.regular&(Q.day>="2026-08-07")];out=o/"extra_ths_window";out.mkdir(exist_ok=True);M=[];zone=datetime.timezone(datetime.timedelta(hours=8));url="https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline"
 for sym,g in Q.groupby("code"):
    a,b=g.day.min(),g.day.max();start=datetime.datetime.fromisoformat(a).replace(tzinfo=zone);end=datetime.datetime.fromisoformat(b).replace(tzinfo=zone)+datetime.timedelta(days=1);code=sym[3:];market="17" if sym.startswith("sh.") else "33"
    body={"code_list":[{"codes":[code],"market":market}],"data_fields":["1","7","8","9","11","13","19"],"trade_class":"intraday","time_period":"min_1","trade_date":-1,"begin_time":int(start.timestamp()*1000),"end_time":int(end.timestamp()*1000)-1,"adjust_type":"actual"};f=out/f"{sym}_{a}_{b}.json"
    if not f.exists():
      req=urllib.request.Request(url,data=json.dumps(body).encode(),method="POST",headers={"User-Agent":"Mozilla/5.0","Content-Type":"application/json","Referer":"https://stock.10jqka.com.cn/"})
      with urllib.request.urlopen(req,timeout=45) as resp:raw=resp.read()
      z=json.loads(raw);assert z["status_code"]==0;f.write_bytes(raw);time.sleep(1.5)
    raw=f.read_bytes();z=json.loads(raw);L=z.get("data",{}).get("quote_data",[]);v=L[0].get("value",[]) if L else []
    if v:
      assert str(L[0]["code"])==code and str(L[0]["market"])==market and L[0]["data_fields"]==body["data_fields"]
      t=pd.to_datetime(pd.Series([x[0] for x in v]),unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
      for dt,n in t.value_counts().items():M.append(dict(symbol=sym,date=dt,rows=int(n),raw_sha=hashlib.sha256(raw).hexdigest(),file=f.name))
    (out/"manifest.json").write_text(json.dumps(M,indent=2));print(sym,a,b,len(v),flush=True)
if __name__=="__main__":main()
