"""Independent public daily source request and alignment; no quote fabrication."""
from pathlib import Path
import argparse,urllib.request,urllib.parse,json,hashlib,time
import numpy as np,pandas as pd
CODES=("510050","510300","510500","510210","159915")
def main():
 p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args().out;m=[]
 for c in CODES:
  params=dict(secid=("0." if c.startswith("15") else "1.")+c,klt="101",fqt="0",beg="20150101",end="20200630",lmt="10000",fields1="f1,f2,f3,f4,f5,f6",fields2="f51,f52,f53,f54,f55,f56,f57")
  url="https://push2his.eastmoney.com/api/qt/stock/kline/get?"+urllib.parse.urlencode(params)
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"}),timeout=15) as r:b=r.read()
   f=a/(c+"_eastmoney.json");f.write_bytes(b);q=json.loads(b)["data"]["klines"]
   d=pd.DataFrame([x.split(",") for x in q],columns=["date","open","close","high","low","volume_lot","amount"]);d.date=d.date.astype(str)
   for k in d.columns[1:]:d[k]=pd.to_numeric(d[k])
   old=pd.read_csv(a/(c+"_daily.csv"));x=old.merge(d,on="date",suffixes=("_tx","_em"));assert x.date.is_unique
   close=abs(x.close_tx-x.close_em);open_err=abs(x.open_tx-x.open_em)
   m.append(dict(code=c,url=url,sha256=hashlib.sha256(b).hexdigest(),eastmoney_days=len(d),overlap=len(x),close_match=float((close<=.0011).mean()),max_close=float(close.max()),open_match=float((open_err<=.0011).mean()),max_open=float(open_err.max()),first=d.date.min(),last=d.date.max()))
   d.to_csv(a/(c+"_eastmoney.csv"),index=False)
  except Exception as e:m.append(dict(code=c,url=url,error=str(e)))
  print(m[-1],flush=True);(a/"eastmoney_probe.json").write_text(json.dumps(m,indent=2));time.sleep(1)
if __name__=="__main__":main()

