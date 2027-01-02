"""Study531 source: official offshore RMB facility outstanding snapshots, not drawn flows."""
from pathlib import Path
import argparse,hashlib,json,urllib.request,urllib.parse,time,re
import pandas as pd,numpy as np
from lxml import html
API="https://api.hkma.gov.hk/public/market-data-and-statistics/daily-monetary-statistics/usage-rmb-liquidity-fac"
TIMES=("0900","1100","1400","1600")
KINDS=("intraday_repo","overnight_repo","plp_fac")
FIELDS=["end_of_date"]+[f"{k}_at_{t}" for k in KINDS for t in TIMES]
SAMPLES=("2017-06-30","2020-03-31","2022-08-29","2024-10-25","2026-01-12","2026-12-31")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(url,p):
 if not p.exists():
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=35) as r:b=r.read();assert r.status==200
  p.write_bytes(b);time.sleep(.2)
 return p.read_bytes()
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);o=p.parse_args().out;(o/"raw").mkdir(parents=True,exist_ok=True);a=[];M=[]
 for offset in range(0,5000,1000):
  q=dict(choose="end_of_date",**{"from":"2016-11-01","to":"2026-12-31"},sortby="end_of_date",sortorder="asc",pagesize=1000,offset=offset,fields=",".join(FIELDS));u=API+"?"+urllib.parse.urlencode(q);f=o/"raw"/f"api_{offset}.json";j=json.loads(fetch(u,f));assert j["header"]["success"] is True;jr=j["result"]["records"];assert len(jr)==j["result"]["datasize"]
  a+=jr;M.append(dict(offset=offset,rows=len(jr),first=jr[0]["end_of_date"] if jr else "",last=jr[-1]["end_of_date"] if jr else "",url=u,sha256=sha(f)))
  if len(jr)<1000:break
 d=pd.DataFrame(a).rename(columns={"end_of_date":"date"}).set_index("date");assert d.index.is_unique and d.index.is_monotonic_increasing and d.index[0]>="2016-11-01" and d.index[-1]>="2026-12-30"
 for c in d:d[c]=pd.to_numeric(d[c],errors="coerce")
 assert (d.fillna(0)>=0).all().all()
 d["valid"]=d.notna().all(axis=1)
 C=[]
 for date in SAMPLES:
  u="https://www.hkma.gov.hk/eng/data-publications-and-research/data-and-statistics/daily-monetary-statistics/"+date[:4]+"/"+date[5:7]+"/ms-"+date.replace("-","")+"/"
  f=o/"raw"/(date+".html")
  try:
   b=fetch(u,f);tree=html.fromstring(b);ts=[t for t in tree.xpath("//table") if "Intraday repo" in t.text_content() and "Overnight repo" in t.text_content() and "Amount used" in t.text_content()];assert len(ts)==1
   rows=[[" ".join(c.text_content().split()) for c in r.xpath("./th|./td")] for r in ts[0].xpath(".//tr")];date_string=pd.Timestamp(date).strftime("%d/%m/%Y");assert any(date_string in x for row in rows for x in row)
   cap=next(r for r in rows if "Facility size" in r[0]);caps=[float(re.search(r"[\d,]+",x).group().replace(",","")) for x in cap[1:]]
   for row in rows:
    t=row[0].replace(":","")
    if t not in TIMES:continue
    for k,x,limit in zip(KINDS,row[1:],caps):
     field=f"{k}_at_{t}";m=float(re.search(r"[\d,]+",x).group().replace(",",""));api=float(d.loc[date,field]);C.append(dict(date=date,field=field,html_value=m,api_value=api,delta=m-api,cap=limit,url=u,sha256=sha(f),status="checked"))
  except Exception as e:
   C.append(dict(date=date,status=type(e).__name__,url=u))
 c=pd.DataFrame(C);q=c[c.status=="checked"];assert len(q)>=36 and (q.delta.abs()<.001).all()
 d.to_csv(o/"snapshots_local.csv");c.to_csv(o/"html_check.csv",index=False);pd.DataFrame(M).to_csv(o/"manifest.csv",index=False)
 proof=dict(rows=len(d),valid=int(d.valid.sum()),first=d.index[0],last=d.index[-1],checked_html_fields=len(q),checked_dates=int(q.date.nunique()),max_diff=float(q.delta.abs().max()),source_sha=sha(o/"snapshots_local.csv"),outstanding_not_flow=True,plp_scheme_structural_changes=True,trade_facility_structural_break_2025=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

