"""Study526 supplementary cloud acquisition of existing Tencent unadjusted ETF daily opening proxies."""
from pathlib import Path
import argparse,datetime,json,hashlib,urllib.request,urllib.parse,time
import pandas as pd
def fetch(url,p,ref):
 if not p.exists():
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":ref}),timeout=30) as r:p.write_bytes(r.read())
 return p.read_bytes()
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args().out;a.mkdir(parents=True,exist_ok=True);manifest=[]
 for c in ("510300","510500"):
  sym="sh"+c;end="2026-12-31";rows={}
  for k in range(8):
   params={"_var":"kline_day","param":f"{sym},day,,{end},640,","r":"0.751892490072597"};url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+urllib.parse.urlencode(params);f=a/f"{c}_daily{k}.json"
   b=fetch(url,f,"https://gu.qq.com/");s=b.decode();x=json.loads(s[s.index("{"):].rstrip(";\r\n "))["data"][sym]["day"];assert x and x[-1][0]<=end
   for z in x:
    if z[0] in rows:assert rows[z[0]][:6]==z[:6]
    rows[z[0]]=z
   manifest.append(dict(code=c,url=url,file=f.name,rows=len(x),first=x[0][0],last=x[-1][0],sha256=hashlib.sha256(b).hexdigest()))
   print(c,k,x[0][0],x[-1][0],flush=True)
   if x[0][0]<"2015-01-01":break
   end=str(datetime.date.fromisoformat(x[0][0])-datetime.timedelta(days=1));time.sleep(.5)
  d=pd.DataFrame([[z[0],*map(float,z[1:6]),float(z[8])*1e4] for z in [rows[d] for d in sorted(rows) if "2015-01-01"<=d<="2026-12-31"]],columns=["date","open","close","high","low","volume_lot","amount"]);assert d.date.min()<="2015-01-10" and d.date.max()>="2026-12-30";assert (d.high>=d[["open","close"]].max(axis=1)).all() and (d.low<=d[["open","close"]].min(axis=1)).all()
  d.to_csv(a/f"{c}_daily.csv",index=False)
  (a/"manifest.json").write_text(json.dumps(manifest,indent=2))
 base="https://raw.githubusercontent.com/carerenx/QMT-expert/872835bd015d573dd0c694e00d9d366d8c90a64d/Stragety/Impulse/DotResearch/20270102/dot_etf_expansion_20270102/"
 for n in ("actions_parsed.csv","actions_effective.csv"):
  b=fetch(base+n,a/n,"https://github.com/carerenx/QMT-expert");assert len(b)>1000
if __name__=="__main__":main()

