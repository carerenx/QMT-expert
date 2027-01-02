"""Study476: contemporaneous PBOC TSF stock and credit composition via government releases."""
from pathlib import Path
import argparse,concurrent.futures,datetime,hashlib,json,re,time,urllib.request,unicodedata
from lxml import html
import pandas as pd
def clean(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",s))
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
 title=[rf"{y}年0?{m}月份?(?:社会融资规模存量|金融统计数据)"]
 if m==12:title+=[rf"{y}年(?:社会融资规模存量|金融统计数据)"]
 if m in (3,6,9):title+=[rf"{y}年(?:一季度|上半年|前三季度|第三季度)(?:社会融资规模存量|金融统计数据)"]
 text=clean(doc.text_content())
 if not any(re.search(p,head) for p in title) and not any(re.search(p,text[:8000]) for p in title) and not (re.search(rf"(?:{y}年)?0?{m}月末社会融资规模存量",text[:10000]) and re.search("央行|人民银行",head)):raise ValueError("month-specific release title absent")
 if not re.search("人民银行|央行",head+text[:10000]):raise ValueError("PBOC attribution absent")
 t=re.search(r"社会融资规模存量(?:为|余额为?|达到?)?([0-9.]+)万亿元[，,]同比(?:增长|上升)([0-9.]+)%",text)
 if not t:raise ValueError("TSF headline absent")
 context=text[max(0,t.start()-80):t.start()]
 if not re.search(rf"(?:{m}月末|{m}月|年末|月末|季末)",context):raise ValueError("month context absent")
 vals=dict(tsf_stock=float(t[1]),tsf_yoy=float(t[2]))
 for key,label in [("loan","对实体经济发放的人民币贷款余额"),("gov","政府债券余额"),("corp","企业债券余额")]:
  z=re.search(label+r"为?([0-9.]+)万亿元[，,]同比(增长|下降|上升|减少)([0-9.]+)%",text[t.start():t.start()+1800])
  if z:vals[key+"_stock"]=float(z[1]);vals[key+"_yoy"]=float(z[3])*(-1 if z[2] in ("下降","减少") else 1)
  else:vals[key+"_stock"]=None;vals[key+"_yoy"]=None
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
 for h in re.findall(r"(20\d{2})[-/]?(\d{2})[-/]?(\d{2})(?=[_/.-])",url):
  try:d=datetime.date(*map(int,h))
  except ValueError:continue
  if begin<=d<=end:date=max(date,d)
 return dict(month=ym,available_date=str(date),**vals,source_url=url,sha256=hashlib.sha256(b).hexdigest(),date_candidates="|".join(map(str,sorted(set(candidates)))),source_class="government" if ".gov.cn" in url else "attributed_original_report")
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True);M=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"))
 def worker(it):
  ym,urls=it;R=[];E=[]
  for u in urls:
   if len(R)>=5:break
   if u=="https://www.bjsjs.gov.cn/ztzl/sjsxy/xyyj/202610/t20261015_765223.shtml":
    E.append(dict(month=ym,url=u,error="internal contradiction corp 36.71/9.7 vs 36.62/9.3; official full report independently verifies latter"));continue
   try:
    f=raw/(ym+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=fetch(u,f);z=parse(b,ym,u);z["raw_file"]=f.name;R.append(z)
   except Exception as e:E.append(dict(month=ym,url=u,error=str(e)))
  return R,E
 R=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
  for i,(r,e) in enumerate(ex.map(worker,sorted(M.items()))):
   R+=r;E+=e
   if (i+1)%12==0:print(i+1,len({x["month"] for x in R}),flush=True)
 D=pd.DataFrame(R);D.to_csv(o/"source_candidates_v3.csv",index=False);pd.DataFrame(E).to_csv(o/"errors_v3.csv",index=False)
 vals=[];conflicts=[]
 for ym,g in D.groupby("month"):
  if any(g[k].dropna().nunique()>1 for k in ["tsf_stock","tsf_yoy","loan_stock","loan_yoy","gov_stock","gov_yoy","corp_stock","corp_yoy"]):conflicts.append(ym);continue
  full=g.dropna(subset=["tsf_yoy","loan_yoy","gov_yoy","corp_yoy"]);z=(full if len(full) else g).sort_values(["available_date"]).iloc[0].to_dict();z["verified_mirrors"]=len(g);vals.append(z)
 V=pd.DataFrame(vals);V.to_csv(o/"monthly_vintages_v3.csv",index=False);print("confirmed",len(V),"of",len(M),"conflicts",conflicts,"missing",sorted(set(M)-set(V.month)));print(pd.DataFrame(E).to_string(index=False))
if __name__=="__main__":main()
