"""Conservative original-date government reposts of PBOC monetary releases (no backfilled money data)."""
from pathlib import Path
import argparse,concurrent.futures,datetime,hashlib,json,re,time,urllib.request
from lxml import html
import pandas as pd
def clean(s):return re.sub(r"\s+","",s)
def fetch(url,path):
 if path.exists():return path.read_bytes()
 for i in range(2):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=15) as r:b=r.read()
   path.write_bytes(b);return b
  except Exception:
   if i==1:raise
   time.sleep(.3)
def decode(b):
 for enc in ("utf8","gb18030"):
  try:
   t=b.decode(enc)
   if "货币" in t or "金融" in t:return t
  except UnicodeDecodeError:pass
 raise ValueError("no readable Chinese financial article")
def parse(b,ym,url):
 y,m=map(int,ym.split("-"));doc=html.fromstring(decode(b));head=clean(" ".join(doc.xpath("//title/text()|//h1//text()|//h2//text()|//meta[@name='ArticleTitle']/@content|//meta[@name='title']/@content")))
 title=[rf"{y}年0?{m}月份?金融统计数据",rf"{y}年0?{m}月份?金融相关数据"]
 if m==12:title+=[rf"{y}年金融统计数据",rf"{y}年全年金融统计数据"]
 if m==3:title+=[rf"{y}年一季度金融统计数据",rf"{y}年第一季度金融统计数据"]
 if m==6:title+=[rf"{y}年上半年金融统计数据"]
 if m==9:title+=[rf"{y}年前三季度金融统计数据",rf"{y}年三季度金融统计数据"]
 text=clean(doc.text_content())
 if not any(re.search(p,head) for p in title):
  if not any(re.search(p,text[:8000]) for p in title):raise ValueError("month-specific release title absent")
 if "人民银行" not in text and "人民银行" not in head:raise ValueError("PBOC attribution absent")
 # Locate the national balances in exact observation month, and extraction from each own clause.
 t=re.search(r"(?:广义货币[（(]M2[）)]|广义货币M2)余额([^；。]{1,130})",text)
 if not t:raise ValueError("M2 balance absent")
 t2=re.search(r"(?:狭义货币[（(]M1[）)]|狭义货币M1)余额([^；。]{1,130})",text[t.start():t.start()+1200])
 if not t2:raise ValueError("M1 balance absent")
 def val(s):
  z=re.search(r"同比(?:增长|上升|上涨)(\d+(?:\.\d+)?)%",s)
  if z:return float(z[1])
  z=re.search(r"同比(?:下降|减少|降低)(\d+(?:\.\d+)?)%",s)
  if z:return -float(z[1])
  if re.search(r"同比(?:持平|零增长)|与上年同期持平",s):return 0.
  raise ValueError("annual growth absent "+s[:60])
 m2=val(t[1]);m1=val(t2[1])
 if not re.search(rf"(?:{m}月末|{m}月|年末|月末|季末)",text[max(0,t.start()-100):t.start()]):raise ValueError("observation month context absent")
 yn=y+(m==12);mn=1 if m==12 else m+1;begin=datetime.date(yn,mn,1);end=(datetime.date(yn+(mn==12),1 if mn==12 else mn+1,1)-datetime.timedelta(days=1));candidates=[]
 def extract(s):
  for h in re.findall(r"(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})",s):
   try:dt=datetime.date(*map(int,h))
   except ValueError:continue
   if begin<=dt<=end:candidates.append(dt)
 # explicit publication metadata
 for e in doc.xpath("//meta[@content]"):
  name=(e.get("name","")+" "+e.get("property","")).lower()
  if any(k in name for k in ("pubdate","publish","created","article:published_time","releasedate","articletime")):extract(e.get("content"))
 # visible publication label or isolated date preceding the data
 header=text[max(0,t.start()-2500):t.start()]
 for z in re.finditer(r"(?:发布时间|发布日期|信息提供日期|发文日期|成文日期|日期|时间|来源[：:]?中国人民银行)[:：]?[^0-9]{0,20}(20\d{2}[-/年.]\d{1,2}[-/月.]\d{1,2})",header):extract(z[1])
 for a in doc.xpath("//text()"):
  if len(a.strip())<40 and re.fullmatch(r"\s*20\d{2}[-/年.]\d{1,2}[-/月.]\d{1,2}日?(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\s*",a):extract(a)
 if not candidates:raise ValueError("published date absent")
 date=max(candidates)
 # if an explicit day is embedded in URL and is later than inferred publication, take conservative later date.
 for h in re.findall(r"(20\d{2})(\d{2})(\d{2})(?=[_/])",url):
  try:d=datetime.date(*map(int,h))
  except ValueError:continue
  if begin<=d<=end:date=max(date,d)
 return dict(month=ym,available_date=str(date),m2_yoy=m2,m1_yoy=m1,source_url=url,sha256=hashlib.sha256(b).hexdigest(),date_candidates="|".join(map(str,sorted(set(candidates)))),m1_definition="new_2025" if ym>="2025-01" else "old")
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True);M=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"))
 def worker(it):
  ym,urls=it;R=[];E=[]
  for u in urls:
   if len(R)>=3:break
   try:
    f=raw/(ym+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=fetch(u,f);z=parse(b,ym,u);z["raw_file"]=f.name;R.append(z)
   except Exception as e:E.append(dict(month=ym,url=u,error=str(e)))
  return R,E
 R=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
  for i,(r,e) in enumerate(ex.map(worker,sorted(M.items()))):
   R+=r;E+=e
   if (i+1)%12==0:print(i+1,len({x["month"] for x in R}),flush=True)
 D=pd.DataFrame(R);D.to_csv(o/"source_candidates.csv",index=False);pd.DataFrame(E).to_csv(o/"errors.csv",index=False)
 vals=[];conflicts=[]
 for ym,g in D.groupby("month"):
  if g[["m2_yoy","m1_yoy"]].drop_duplicates().shape[0]>1:conflicts.append(ym);continue
  z=g.sort_values("available_date").iloc[0].to_dict();z["verified_mirrors"]=len(g);vals.append(z)
 V=pd.DataFrame(vals);V.to_csv(o/"monthly_vintages.csv",index=False);print("confirmed",len(V),"of",len(M),"conflicts",conflicts,"missing",sorted(set(M)-set(V.month)));print(pd.DataFrame(E).to_string(index=False))
if __name__=="__main__":main()
