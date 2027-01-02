"""Fetch and verify contemporaneous NBS direct CPI/PPI data publications."""
from pathlib import Path
import argparse,concurrent.futures,datetime,hashlib,json,re,urllib.request,time
from lxml import html
import pandas as pd
def clean(s):return re.sub(r"\s+","",s)
def dateparse(d,month,url):
 y,m=map(int,month.split("-"));y+=m==12;m=1 if m==12 else m+1
 begin=datetime.date(y,m,1);end=datetime.date(y,m,23)
 vals=[]
 for t in d.xpath('//meta[@name="PubDate"]/@content|//div[contains(@class,"detail-title-des")]//text()|//div[contains(@class,"date")]//text()|//p//text()|//td//text()|//text()[contains(.,"发布时间")]'):
  if len(t)>100:continue
  for a in re.findall(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})",t):
   try:dt=datetime.date(*map(int,a))
   except ValueError:continue
   if begin<=dt<=end:vals.append(dt)
 if not vals:
  for t in d.xpath("//text()"):
   if not 9<len(t.strip())<26:continue
   a=re.fullmatch(r"\s*(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})日?(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\s*",t)
   if a:
    dt=datetime.date(*map(int,a.groups()))
    if begin<=dt<=end:vals.append(dt)
 if len(set(vals))!=1:raise ValueError("release date absent/conflicting: "+str(vals))
 dt=vals[0]
 return str(dt)
def fetch(url,path):
 if not path.exists():
  for i in range(2):
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=15) as rr:b=rr.read()
    path.write_bytes(b);break
   except Exception:
    if i==1:raise
    time.sleep(.25)
 return path.read_bytes()
def parse(b,month,kind,url):
 d=html.fromstring(b.decode("utf8"));y,m=map(int,month.split("-"));term="居民消费价格" if kind=="cpi" else "工业生产者(?:出厂)?价格"
 h=[clean(t) for t in d.xpath("//h1//text()|//title/text()|//meta[@name='ArticleTitle']/@content")]
 if not any(re.search(rf"{y}年0?{m}月份?{term}",v) for v in h):
  t=clean(d.text_content())[:10000]
  if not re.search(rf"{y}年0?{m}月份?{term}(?:同比|环比|涨跌)",t):raise ValueError("not matching direct data headline "+str(h)[:100])
 date=dateparse(d,month,url)
 tables=[]
 for t in d.xpath("//table"):
  rows=[[clean(td.text_content()) for td in tr.xpath("./td|./th")] for tr in t.xpath(".//tr")]
  for row in rows:
   if row and ((kind=="cpi" and re.fullmatch("居民消费价格(?:总指数)?|全国居民消费价格",row[0])) or (kind=="ppi" and re.fullmatch("(?:一、)?工业生产者出厂价格(?:指数)?",row[0]))):
    if len(row)>=3:
     try:vals=[float(s.replace("−","-")) for s in row[1:3]]
     except ValueError:continue
     headers=next(("".join(row0) for row0 in rows[:4] if "环比" in "".join(row0) and "同比" in "".join(row0)),"")
     if "环比" in headers and "同比" in headers and headers.index("环比")<headers.index("同比"):tables.append((vals,row))
 if not tables:raise ValueError("no verified headline table row")
 assert len({tuple(v[0]) for v in tables})==1
 mom,yoy=tables[0][0]
 return dict(month=month,kind=kind,release_date=date,mom=mom,yoy=yoy,url=url,sha256=hashlib.sha256(b).hexdigest(),table_values=tables[0][1][:3])
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"direct_raw";raw.mkdir(exist_ok=True);M=json.loads((o/"direct_urls.json").read_text(encoding="utf-8-sig"))
 jobs=[(ym,k,v) for ym,ks in M.items() for k,v in ks.items()]
 def worker(x):
  ym,k,urls=x;errors=[];results=[]
  for u in urls:
   try:
    f=raw/(ym+"_"+k+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=fetch(u,f);r=parse(b,ym,k,u);r["raw_file"]=f.name;results.append(r)
   except Exception as e:errors.append(dict(month=ym,kind=k,url=u,error=str(e)))
   if results:break
  return results,errors
 R=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
  for i,(r,e) in enumerate(pool.map(worker,jobs)):
   R+=r;E+=e
   if (i+1)%24==0:print(i+1,len(R),flush=True)
 pd.DataFrame(R).to_csv(o/"direct_vintages.csv",index=False);pd.DataFrame(E).to_csv(o/"direct_errors.csv",index=False);print("success",len(R),"of",len(jobs));print("missing",sorted(set((m,k) for m,k,_ in jobs)-set((x["month"],x["kind"]) for x in R)))
if __name__=="__main__":main()
