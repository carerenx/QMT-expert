"""Study525: HSAHP public chart history and official government monthly historical closes."""
import argparse,concurrent.futures,hashlib,json,pathlib,re,subprocess,time,urllib.parse,urllib.request
import pandas as pd
HSI="https://www.hsi.com.hk/api/wsit-hsi-ddoc-ea-public-website-proxy/v1/product-data/pub/indexes/metadata/v2"
REF="https://www.hsi.com.hk/en-hk/indexes/all-indexes/index-details/?seriesCode=ahpremium"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(url,path,referer=None):
 if path.exists():return
 h={"User-Agent":"Mozilla/5.0","Accept":"*/*"}
 if referer:h["Referer"]=referer
 with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=50) as f:
  b=f.read();assert f.status==200 and len(b)>1000
 path.write_bytes(b)
def govurl(y,m,h):
 stem=f"B1010002{y}MM{m:02d}B0100.pdf"
 return (f"https://www.statistics.gov.hk/pub/{stem}" if h==0 else f"https://www.censtatd.gov.hk/en/data/stat_report/product/B1010002/att/{stem}")
def government(y,o):
 path=o/"raw"/f"{y}-01.pdf";errs=[]
 for i in (0,1):
  u=govurl(y,1,i)
  try:fetch(u,path);assert path.read_bytes()[:4]==b"%PDF";return y,path,u
  except Exception as e:errs.append(str(e))
 raise RuntimeError((y,errs))
def parse_monthly(path,year):
 text=subprocess.check_output(["pdftotext","-layout",str(path),"-"],text=True,encoding="utf8")
 pages=text.split("\f");found=[]
 for i,t in enumerate(pages):
  if not ("Premium" in t and "Year" in t and "Month" in t and "Hang Seng" in t and ("Cross-market" in t or "Cross-Market" in t or "Mainland-listed" in t)):continue
  lines=t.splitlines()
  head=[j for j,l in enumerate(lines) if re.search(r"\bYear +Month +Day\b",l)]
  if len(head)!=1:continue
  j=head[0];heads=lines[max(0,j-12):j+3];p=[l.index("Premium") for l in heads if "Premium" in l]
  if not p:continue
  pr=p[-1]+3.5;hy=lines[j];ym=hy.index("Month");dy=hy.index("Day")
  # Column starts are anchored on the table's Year/Month/Day headers.
  if ym<5 or dy<=ym:continue
  annual={};monthly={};daily=[];current=None
  for l in lines[j+1:]:
   if "Note" in l or "Source" in l:break
   nums=list(re.finditer(r"(?:\d{1,3}(?:[ ,]\d{3})+|\d+)\.\d{2}",l))
   if len(nums)<2:continue
   n=min(nums,key=lambda n:abs((n.start()+n.end())/2-pr));val=float(n.group().replace(" ","").replace(",",""))
   if not 40<val<400:raise ValueError((year,i,l,n.group()))
   # Year starts at 0, month and day right-aligned under their narrow headers.
   prefix=l[:nums[0].start()]; y=prefix[:max(4,ym-2)].strip();m=prefix[max(4,ym-2):dy-2].strip();day=prefix[dy-2:].strip()
   if y:
    if not y.isdigit() or len(y)!=4:continue
    current=int(y)
   if not m and not day and y:annual[current]=val
   elif m and not day and current is not None:
    if not m.isdigit() or not 1<=int(m)<=12:continue
    key=f"{current}-{int(m):02d}";assert key not in monthly;monthly[key]=val
   elif day and current==year:daily.append(val)
  target={k:v for k,v in monthly.items() if k.startswith(str(year)+"-")}
  if len(target)==12:
   assert annual.get(year)==target[f"{year}-12"],(year,annual,target)
   if daily:assert daily[-1]==target[f"{year}-12"],(year,daily[-1],target[f"{year}-12"])
   found.append((i+1,target,annual.get(year),daily[-1] if daily else None))
 assert len(found)==1,(path,year,[(x[0],len(x[1])) for x in found])
 return found[0]
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args();o=a.out;(o/"raw").mkdir(parents=True,exist_ok=True)
 f=o/"raw"/"chart.json";url=HSI+"?"+urllib.parse.urlencode(dict(data="valueHistoryPub",indexCodes="01044.00",language="eng"));fetch(url,f,REF);j=json.loads(f.read_bytes());assert j["code"]=="0" and len(j["data"])==1;d=j["data"][0];assert d["indexCode"]=="01044.00" and "AH Premium" in d["indexName"]
 v=pd.DataFrame(d["valueHistory"]);v["close"]=pd.to_numeric(v.close);assert v.date.is_unique and v.date.is_monotonic_increasing and (v.close>0).all();v["month"]=v.date.str[:7];q=v.groupby("month").tail(1).set_index("month")
 R=[];A=[];errors=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
  fs={ex.submit(government,y,o):y for y in range(2014,2023)}
  for f0 in concurrent.futures.as_completed(fs):
   y=fs[f0]
   try:
    _,path,u=f0.result();pg,vals,annual,last= parse_monthly(path,y-1);A.append(dict(issue=f"{y}-01",source="government_pdf",url=u,sha256=sha(path),page=pg,dec_annual=annual,dec_latest_daily=last));R.extend(dict(month=k,close=w,source=f"government_{y}-01") for k,w in vals.items());print(y,len(vals),flush=True)
   except Exception as e:errors.append(f"{y}: {e}");print(errors[-1],flush=True)
 old=pd.DataFrame(R).sort_values("month");old.to_csv(o/"government_partial.csv",index=False);pd.DataFrame(A).to_csv(o/"government_audit.csv",index=False)
 (o/"errors.json").write_text(json.dumps(errors,indent=2))
 if errors:raise RuntimeError(errors)
 assert len(old)==108 and old.month.is_unique;over=old.set_index("month").join(q[["close"]],how="inner",lsuffix="_gov",rsuffix="_official");assert len(over)>=1 and (abs(over.close_gov-over.close_official)<.011).all();over.to_csv(o/"overlap.csv")
 for month,x in q.iterrows():
  if month>old.month.iloc[-1] and month<="2026-11":R.append(dict(month=month,close=x.close,source="hsi_public_chart"))
 t=pd.DataFrame(R).sort_values("month");assert len(t)==167 and t.month.is_unique;t.to_csv(o/"monthly_premium_local.csv",index=False)
 proof=dict(months=len(t),government_months=len(old),chart_days=len(v),chart_first=v.date.iloc[0],chart_last=v.date.iloc[-1],chart_sha=sha(o/"raw"/"chart.json"),public_chart_url=url,overlap=len(over),max_abs_diff=float(abs(over.close_gov-over.close_official).max()),monthly_sha=sha(o/"monthly_premium_local.csv"),government_vintage_caveat=True,no_paid_data=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

