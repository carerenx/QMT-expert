"""Older M2 source audit, actual original dated PBOC release or contemporaneous attributable reporting."""
from pathlib import Path
import argparse,concurrent.futures,datetime,hashlib,json,re,unicodedata
from urllib.parse import urlparse
from lxml import html
import pandas as pd
from fetch import fetch,decode,parse as strict_parse
def normalized(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",s))
def source_class(url):
 h=urlparse(url).hostname or ""
 if h.endswith(".gov.cn"):return "government"
 if any(h.endswith(x) for x in ("people.com.cn","xinhuanet.com","news.cn","cs.com.cn","cnfin.com","chinanews.com","chinanews.com.cn","cnr.cn","chinagate.cn","ce.cn")):return "state_news"
 if any(h.endswith(x) for x in ("cirea.org.cn","agents.org.cn","chinafga.org","cnafc.org","bjifia.com.cn")):return "industry_repost"
 return "attributed_news"
def fallback(b,ym,url):
 y,m=map(int,ym.split("-"));doc=html.fromstring(decode(b));head=normalized(" ".join(doc.xpath("//title/text()|//h1//text()|//h2//text()|//meta[@name='ArticleTitle']/@content|//meta[@name='title']/@content")))
 text=normalized(doc.text_content());ny=y+(m==12);nm=1 if m==12 else m+1
 begin=datetime.date(ny,nm,1);end=(datetime.date(ny+(nm==12),1 if nm==12 else nm+1,1)-datetime.timedelta(days=1))
 if not re.search("人民银行|央行",text[:10000]):raise ValueError("central bank attribution absent")
 # match exact month in preceding local clause (never use an adjacent prior month or generic article).
 cand=[]
 pats=[r"(?:广义货币(?:供应量)?\(?M2\)?|M2(?:余额|增速)?)[^。；;！？!?]{0,110}?同比(?:增长|增速为|增加|增|上升|下降|降低)(-?\d+(?:\.\d+)?)%",r"(?:广义货币(?:供应量)?\(?M2\)?|M2)[^。；;！？!?]{0,50}?(?:增长|增速为)(\d+(?:\.\d+)?)%"]
 for pat in pats:
  for z in re.finditer(pat,text[:30000]):
   ctx=text[max(0,z.start()-75):z.start()]
   # context must refer to explicit observation month, or year end
   match=re.search(rf"(?:{y}年)?0?{m}月(?:末|份)?[，,:：的我国全国人民币]*(?:我国)?$",ctx)
   if m==12 and re.search(rf"(?:{y}年末|{y}年底|年末|年底)[，,:：的我国全国]*$",ctx):match=True
   if not match:continue
   if re.search(r"同比下降|同比降低",z[0]):v=-float(z[1])
   else:v=float(z[1])
   if 0<=v<=40:cand.append((v,z.start()))
 if not cand:raise ValueError("exact M2/month clause absent")
 if len({x[0] for x in cand})>1:raise ValueError("conflicting exact M2 clauses "+str(cand[:4]))
 m2,pos=cand[0]
 # date: visible metadata / header / date-bearing article URL (latter corroborates explicit release attribution).
 dates=[]
 def ext(s,kind):
  s=unicodedata.normalize("NFKC",s)
  for h in re.findall(r"(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})",s):
   try:d=datetime.date(*map(int,h))
   except:continue
   if begin<=d<=end:dates.append((d,kind))
 for e in doc.xpath("//meta[@content]"):
  name=(e.get("name","")+" "+e.get("property","")).lower()
  if any(k in name for k in ("pubdate","publish","created","article:published_time","releasedate","articletime")):ext(e.get("content"),"meta")
 for z in doc.xpath("//text()"):
  z=z.strip()
  if len(z)<120 and re.search(r"20\d{2}[-/年.]",z):ext(z,"visible")
 # URL fallback only for reputable real reports with explicit month and central bank attribution
 vis=list(dates)
 for h in re.findall(r"(20\d{2})[-/]?(\d{2})[-/]?(\d{2})(?=[_/.\-])",url):
  try:d=datetime.date(*map(int,h))
  except:continue
  if begin<=d<=end:dates.append((d,"dated_url"))
 if not dates:raise ValueError("publication date absent")
 date=max(x[0] for x in dates)
 # Reject URL-only on industry sources or non-state news (may be reposted by undated aggregator).
 if not vis and source_class(url) not in ("state_news","government"):raise ValueError("undated non-state source")
 return dict(month=ym,available_date=str(date),m2_yoy=m2,m1_yoy=None,source_url=url,sha256=hashlib.sha256(b).hexdigest(),date_candidates="|".join(f"{x}:{k}" for x,k in sorted(set(dates))),m1_definition="old",parse_class="explicit_month_report",source_class=source_class(url))
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True);M=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"))
 def work(it):
  ym,urls=it;R=[];E=[]
  for u in dict.fromkeys(urls):
   try:
    f=raw/(ym+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=fetch(u,f)
    try:z=strict_parse(b,ym,u);z["parse_class"]="original_report";z["source_class"]=source_class(u)
    except Exception:z=fallback(b,ym,u)
    z["raw_file"]=f.name;R.append(z)
   except Exception as e:E.append(dict(month=ym,url=u,error=str(e)))
  return R,E
 R=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
  for i,(r,e) in enumerate(ex.map(work,sorted(M.items()))):
   R+=r;E+=e
   if (i+1)%10==0:print(i+1,len({x["month"] for x in R}),flush=True)
 D=pd.DataFrame(R);D.to_csv(o/"source_candidates_v2.csv",index=False);pd.DataFrame(E).to_csv(o/"errors_v2.csv",index=False)
 vals=[];conf=[]
 for ym,g in D.groupby("month"):
  if g.m2_yoy.nunique()!=1:conf.append(ym);continue
  # use earliest verified date, retain all rows and source types.
  z=g.sort_values(["available_date","source_class"]).iloc[0].to_dict();z["verified_mirrors"]=len(g);vals.append(z)
 V=pd.DataFrame(vals);V.to_csv(o/"monthly_vintages_v2.csv",index=False);print("confirmed",len(V),"of",len(M),"conflicts",conf,"missing",sorted(set(M)-set(V.month)));print(pd.DataFrame(E).to_string(index=False))
if __name__=="__main__":main()
