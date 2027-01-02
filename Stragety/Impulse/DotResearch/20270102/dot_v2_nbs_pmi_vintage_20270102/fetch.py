"""Collect original monthly NBS PMI publication vintage, not a later revised yearly table."""
import argparse,concurrent.futures,datetime,hashlib,json,re,urllib.request,time
from pathlib import Path
from lxml import html
import pandas as pd
def clean(s):return re.sub(r"\s+","",s)
def decode(b):
 for enc in ("utf-8","gb18030"):
  try:
   t=b.decode(enc)
   if "采购经理指数" in t:return t
  except UnicodeDecodeError:pass
 raise ValueError("cannot decode NBS release")
def dateparse(d,month,url):
 y,m=map(int,month.split("-"));begin=datetime.date(y,m,25);end=datetime.date(y+(m==12),1 if m==12 else m+1,10)
 dates=[]
 for x in d.xpath('//meta[@name="PubDate"]/@content|//div[contains(@class,"detail-title-des")]//text()|//div[contains(@class,"date")]//text()'):
  for a in re.findall(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})",x):
   try:dt=datetime.date(*map(int,a))
   except ValueError:continue
   if begin<=dt<=end:dates.append((dt,"visible/date meta"))
 # The information-disclosure page clearly labels original document date.
 for t in d.xpath("//text()"):
  if not 4<len(t.strip())<100:continue
  if "成文日期" in t or re.fullmatch(r"\s*20\d{2}年\d{1,2}月\d{1,2}日\s*",t):
   for a in re.findall(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})",t):
    try:dt=datetime.date(*map(int,a))
    except ValueError:continue
    if begin<=dt<=end:dates.append((dt,"document date"))
 if not dates:
  for t in d.xpath("//text()"):
   if not 9<len(t.strip())<25:continue
   a=re.fullmatch(r"\s*(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?:\s+\d{1,2}:\d{2})?\s*",t)
   if a:
    dt=datetime.date(*map(int,a.groups()))
    if begin<=dt<=end:dates.append((dt,"visible date"))
 if not dates:raise ValueError("no independent visible release date")
 dates0={x[0] for x in dates}
 if len(dates0)>1:raise ValueError("conflicting dates: "+str(dates))
 dt=dates[0][0]
 # if URL filename is in the original publication window it must agree; migrated archives not used as dates.
 a=re.search(r"/t(20\d{6})_",url)
 if a:
  try:u=datetime.datetime.strptime(a.group(1),"%Y%m%d").date()
  except ValueError:u=None
  if u and begin<=u<=end and u!=dt:raise ValueError("URL date versus visible mismatch")
 return str(dt),dates[0][1]
def parse(b,month,url):
 d=html.fromstring(decode(b));y,m=map(int,month.split("-"));target=f"{y}年{m}月中国采购经理指数运行情况"
 h=[clean(t) for t in d.xpath("//h1//text()|//title/text()|//meta[@name='ArticleTitle']/@content")]
 if not any(target in x for x in h):
  text=clean(d.text_content())
  if target not in text[:18000]:raise ValueError("wrong official current month title")
 date,ev=dateparse(d,month,url)
 tables=[]
 for t in d.xpath("//table"):
  z=[[clean(td.text_content()) for td in tr.xpath("./td|./th")] for tr in t.xpath(".//tr")]
  row=[r for r in z if r and re.fullmatch(rf"{y}年0?{m}月",r[0])]
  if row:tables.append((z,row[-1]))
 if len(tables)<3:raise ValueError("tables incomplete")
 # manufacturing composite table, other manufacturing indicators table, nonmanufacturing
 z,a=tables[0];h0="".join("".join(row) for row in z[:4])
 if not all(k in h0 for k in ("PMI","生产","新订单","原材料","库存","从业人员","供应商配送时间")):raise ValueError("headline table header mismatch "+h0[:140])
 z,c=tables[1];h1="".join("".join(row) for row in z[:4])
 if not all(k in h1 for k in ("新出口订单","进口","产成品库存","在手订单")):raise ValueError("inventory table header mismatch "+h1[:140])
 z,n=tables[2];h2="".join("".join(row) for row in z[:4])
 if not all(k in h2 for k in ("商务活动","新订单","投入品价格","销售价格")):raise ValueError("nonmanufacturing table header mismatch "+h2[:140])
 if not len(a)==7 or len(c) not in (8,9) or len(n)<6:raise ValueError("columns mismatch "+str([a,c,n]))
 if (len(c)!=9 or len(n)<7) and month!="2022-12":raise ValueError("unexpected missing optional columns")
 if len(c)==8 and "生产经营活动预期" in h1:raise ValueError("unexpected missing expectations column")
 va=[float(x) for x in a[1:]];vc=[float(x) for x in c[1:]];vn=[float(x) for x in n[1:]]
 if not all(0<x<=100 for x in va+vc+vn):raise ValueError("invalid number")
 return dict(month=month,release_date=date,date_evidence=ev,pmi=va[0],production=va[1],new_orders=va[2],raw_inventory=va[3],employment=va[4],supplier_delivery=va[5],export_orders=vc[0],imports=vc[1],purchase=vc[2],input_prices=vc[3],output_prices=vc[4],finished_inventory=vc[5],backlog=vc[6],expectations=vc[7] if len(vc)>7 else None,nonmfg_activity=vn[0],nonmfg_orders=vn[1],url=url,sha256=hashlib.sha256(b).hexdigest())
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--workers",type=int,default=5);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True);urls=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"))
 def work(item):
  month,arr=item;rows=[];errors=[]
  # Prefer actual original-calendar disclosure/announcement; migrated page still original visible date.
  yy,mm=map(int,month.split("-"));near=lambda u:bool(re.search(r"/t"+str(yy)+f"{mm:02d}",u)) or "xxgk/sjfb" in u
  arr=sorted(set(arr),key=lambda u:(not near(u),"zxfbhjd" in u,u))
  for j,url in enumerate(arr):
   if len(rows)>=2:break
   try:
    f=raw/(month+"_"+hashlib.sha256(url.encode()).hexdigest()[:10]+".html")
    if f.exists():b=f.read_bytes()
    else:
     with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=15) as rr:b=rr.read()
     f.write_bytes(b)
    record=parse(b,month,url);record["raw_file"]=f.name;rows.append(record)
   except Exception as e:errors.append(dict(month=month,url=url,error=str(e)))
  return rows,errors
 results=[];errors=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
  for i,(rows,err) in enumerate(ex.map(work,sorted(urls.items()))):
   results+=rows;errors+=err
   if (i+1)%12==0:print("processed",i+1,"months successful",len({x["month"] for x in results}),flush=True)
 P=pd.DataFrame(results);P.to_csv(o/"candidate_records.csv",index=False);pd.DataFrame(errors).to_csv(o/"errors.csv",index=False)
 if len(P):
  keys=["release_date","pmi","production","new_orders","raw_inventory","employment","supplier_delivery","export_orders","imports","purchase","input_prices","output_prices","finished_inventory","backlog","expectations","nonmfg_activity","nonmfg_orders"]
  consensus=P.groupby("month")[keys].nunique().max(axis=1)
  conflict=consensus[consensus>1].index.tolist()
  V=P[~P.month.isin(conflict)].drop_duplicates("month").copy();V["matched_pages"]=V.month.map(P.groupby("month").size());V.to_csv(o/"vintage.csv",index=False)
 else:V=P;conflict=[]
 print(json.dumps(dict(months=len(V),conflict=conflict,missing=sorted(set(urls)-set(V.month if len(V) else [])),candidates=len(P),errors=len(errors))),flush=True)
if __name__=="__main__":main()

