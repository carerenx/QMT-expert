"""Acquire supplementary 2015-2019 ETF trade-price history for independent
time stress. 2020+ remains primary. Public data, no trading account."""
from pathlib import Path
import argparse,datetime,json,hashlib,urllib.request,urllib.parse,time
import pandas as pd
CODES=("510050","510300","510500","510210","159915")
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"}),timeout=30) as r:return r.read()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args().out;a.mkdir(parents=True,exist_ok=True)
    manifest=[]
    for c in CODES:
        sym=("sz" if c.startswith("15") else "sh")+c;end="2020-06-30";rows={}
        for k in range(4):
            params={"_var":"kline_day","param":f"{sym},day,,{end},640,","r":"0.751892490072597"}
            url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+urllib.parse.urlencode(params);f=a/f"{c}_daily{k}.json"
            if not f.exists():f.write_bytes(get(url));time.sleep(.5)
            b=f.read_bytes();s=b.decode();q=json.loads(s[s.index("{"):].rstrip(";\r\n "))["data"][sym]["day"];assert q and q[-1][0]<=end
            for r in q:
                if r[0] in rows:assert rows[r[0]][:6]==r[:6]
                rows[r[0]]=r
            manifest.append(dict(code=c,url=url,file=f.name,rows=len(q),first=q[0][0],last=q[-1][0],sha256=hashlib.sha256(b).hexdigest()))
            if q[0][0]<"2015-01-01":break
            end=str(datetime.date.fromisoformat(q[0][0])-datetime.timedelta(days=1))
        d=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in [rows[d] for d in sorted(rows) if "2015-01-01"<=d<="2020-06-30"]],columns=["date","open","close","high","low","volume_lot","amount"])
        assert d.date.min()<="2015-01-10" and d.date.max()>="2020-06-25"
        assert (d.high>=d[["open","close"]].max(axis=1)).all() and (d.low<=d[["open","close"]].min(axis=1)).all()
        d.to_csv(a/f"{c}_daily.csv",index=False);print(c,len(d),d.date.min(),d.date.max(),flush=True)
        (a/"manifest.json").write_text(json.dumps(manifest,indent=2))
if __name__=="__main__":main()

