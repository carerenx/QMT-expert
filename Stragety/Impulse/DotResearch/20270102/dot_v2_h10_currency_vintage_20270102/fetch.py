"""Study468 official H10 actual weekly releases (not current daily series as publication clock)."""
from pathlib import Path
import argparse,concurrent.futures,datetime,hashlib,json,re,time,urllib.request
from lxml import html
import pandas as pd,numpy as np
BASE="https://www.federalreserve.gov/releases/h10/"
def get(url,path):
 if path.exists():return path.read_bytes()
 for j in range(3):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=20) as r:b=r.read()
   path.write_bytes(b);return b
  except Exception:
   if j==2:raise
   time.sleep((j+1)*.4)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(b,release):
 d=html.fromstring(b);p=[t for t in d.xpath("//text()") if "Release Date:" in t]
 assert len(p)==1
 header=pd.Timestamp(re.sub(r"\s+"," ",p[0].split("Release Date:")[-1]).strip());nominal=pd.Timestamp(release); title=" ".join(d.xpath("//title/text()")); tm=re.search(r"([A-Za-z]+\s+\d{1,2},\s+20\d{2})",title); title_date=pd.Timestamp(tm[1]) if tm else nominal;rel=max(header,nominal,title_date)
 tables=[]
 for table in d.xpath("//table"):
  rows=[[re.sub(r"\s+"," ",t.text_content()).strip() for t in tr.xpath("./th|./td")] for tr in table.xpath(".//tr")]
  if any(r and r[0]=="CHINA, P.R." for r in rows):tables.append(rows)
 assert len(tables)==1;rows=tables[0];head=rows[0];assert head[:2]==["COUNTRY","CURRENCY"] and len(head)==7
 times=[]
 for h in head[2:]:
  s=h.replace(".","");dt=pd.Timestamp(s+" "+str(nominal.year))
  if dt>nominal:dt=dt.replace(year=dt.year-1)
  assert 0<(nominal-dt).days<=10;times.append(dt)
 assert times==sorted(times) and all(x.weekday()==i for i,x in enumerate(times))
 series={"cny":"CHINA, P.R.","broad":"1) BROAD","afe":"2) AFE","eme":"3) EME","jpy":"JAPAN","krw":"KOREA","twd":"TAIWAN","eur":"*EMU MEMBERS"}
 vals={}
 for k,n in series.items():
  v=[r for r in rows if r and (r[0]==n or (k=="krw" and "KOREA" in r[0]))]
  assert len(v)==1 and len(v[0])==7,(k,v)
  vals[k]=[np.nan if x.upper() in ("ND","N/A","") else float(x.replace(",","")) for x in v[0][2:]]
 known=(rel+pd.Timedelta(hours=23,minutes=59)).tz_localize("America/New_York").tz_convert("Asia/Shanghai")
 out=[]
 for i,day in enumerate(times):out.append(dict(observation_date=day.strftime("%Y-%m-%d"),release_date=rel.strftime("%Y-%m-%d"),archive_date=nominal.strftime("%Y-%m-%d"),header_date=header.strftime("%Y-%m-%d"),title_date=title_date.strftime("%Y-%m-%d"),known_cn_time=str(known),**{k:v[i] for k,v in vals.items()}))
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 src=get(BASE+"releaseDates.json",o/"releaseDates.json");j=json.loads(src);dates=sorted({d for y in j for m in y["Months"] for d in m["Dates"] if "20191001"<=d<="20261228"})
 def work(date):
  url=BASE+date+"/";path=raw/(date+".html")
  try:
   b=get(url,path);return parse(b,date),dict(release=date,url=url,sha256=sha(b),bytes=len(b)),None
  except Exception as e:return [],None,dict(release=date,url=url,error=str(e))
 R=[];M=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  for i,(r,m,e) in enumerate(pool.map(work,dates)):
   R+=r
   if m:M.append(m)
   if e:E.append(e)
   if (i+1)%40==0:print(i+1,len(M),flush=True)
 A=pd.DataFrame(R);A.to_csv(o/"daily_release_vintage.csv",index=False);pd.DataFrame(M).to_csv(o/"source_manifest.csv",index=False);pd.DataFrame(E).to_csv(o/"errors.csv",index=False);print("pages",len(M),"of",len(dates),"rows",len(A));print(E)
 assert len(A)==5*len(M)
 duplicates=A[A.observation_date.duplicated(False)].copy();duplicates.to_csv(o/"duplicate_observations.csv",index=False)
 A=A.sort_values(["release_date","archive_date","observation_date"]);first=A.drop_duplicates("observation_date",keep="first").sort_values("observation_date");assert first.observation_date.is_unique;first.to_csv(o/"first_release_conservative.csv",index=False)
 assert not E
 (o/"proof.json").write_text(json.dumps(dict(releases=len(M),expected=len(dates),rows=len(A),release_dates_sha=sha(src),missing=len(E),unique_observations=len(first),duplicate_rows=len(duplicates),date_disagreement_pages=int(A[A.archive_date.ne(A.header_date)|A.archive_date.ne(A.title_date)].archive_date.nunique()),vintage_csv_sha=sha((o/"daily_release_vintage.csv").read_bytes())),indent=2))
if __name__=="__main__":main()
