"""Study514: official original monthly SSE new account openings, not unique investors."""
from pathlib import Path
import argparse,hashlib,json,re,time,urllib.request,urllib.parse,html
import pandas as pd,pypdfium2 as pdf, numpy as np
BASE="https://www.sse.com.cn";LIST=BASE+"/aboutus/publication/monthly/documents/";REF=BASE+"/aboutus/publication/monthly/investor/";API="https://query.sse.com.cn/commonQuery.do"
def sha(b):return hashlib.sha256(b).hexdigest()
def fetch(f,url,ref,delay=.7):
 if f.exists():return f.read_bytes()
 q=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":ref})
 with urllib.request.urlopen(q,timeout=45) as r:assert r.status==200;b=r.read()
 f.write_bytes(b);time.sleep(delay);return b
def parse_pdf(b,month):
 d=pdf.PdfDocument(b); rows=[];num=r"(-?[\d,]+\.\d+)"
 pattern=re.compile(r"(?m)^\s*(20\d{2}\.\d{2})\s+"+r"\s+".join([num]*6)+r"\s*$")
 for i in range(len(d)-1,-1,-1):
  p=d[i];tp=p.get_textpage();t=tp.get_text_range();tp.close();p.close()
  if "New Shareholder" not in t and "\u80a1\u7968\u8d26\u6237\u65b0\u5f00\u6237" not in t and "\u80a1\u7968\u5e10\u6237\u65b0\u5f00\u6237" not in t:continue
  t=re.sub(r"(?<=\d)\.\s+(?=\d{4}\b)",".",t)
  a=pattern.findall(t)
  if any(x[0].replace(".","-")==month for x in a):
   rows.extend((i+1,x) for x in a);break
 d.close();z=[(pg,x) for pg,x in rows if x[0].replace(".","-")==month]
 if len(z)!=1:return [np.nan]*6,None,rows,"parse_missing_or_ambiguous"
 pg,x=z[0];y=[float(v.replace(",","")) for v in x[1:]]
 if not(min(y)>=0 and abs(y[0]-y[2]-y[4])<.002 and abs(y[1]-y[3]-y[5])<.002):return [np.nan]*6,pg,rows,"published_row_arithmetic_conflict:"+str(y)
 return y,pg,rows,"valid"
def api(o,month,which):
 md=month.replace("-","");sql="COMMON_SSE_TZZ_M_STOCK_ACCT_C" if which=="stock" else "COMMON_SSE_TZZ_M_ALL_ACCT_C"
 q=urllib.parse.urlencode(dict(jsonCallBack="callback",sqlId=sql,isPagination="false",MDATE=md));url=API+"?"+q;b=fetch(o/"raw"/f"{month}_{which}.json",url,REF)
 t=b.decode("utf-8");j=json.loads(t[t.find("{"):t.rfind("}")+1]);v=j["result"];assert len(v)>=12
 a=[x for x in v if x["TERM"]==month.replace("-",".")];assert len(a)==1 and a[0]["MDATE"]==md
 return a[0],v,url,sha(b)
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;(o/"raw").mkdir(parents=True,exist_ok=True)
 links={};audit=[];records=[];cross=[]
 for i in range(1,10):
  url=LIST+("s_list.shtml" if i==1 else f"s_list_{i}.shtml");b=fetch(o/"raw"/f"index_{i}.html",url,LIST);t=b.decode("utf-8")
  for link,title in re.findall(r'href="([^"]+\.pdf)"[^>]*title="([^"]+)"',t):
   m=re.search(r"(\d{2})\u5e74(\d{1,2})\u6708",html.unescape(title))
   if m:
    month=f"20{m.group(1)}-{int(m.group(2)):02d}";assert month not in links or links[month]==BASE+link;links[month]=BASE+link
  print("index",i,len(links),flush=True)
 pd.DataFrame(sorted(links.items()),columns=["month","url"]).to_csv(o/"index.csv",index=False)
 dates=pd.period_range("2013-01","2021-12",freq="M").astype(str);assert set(dates)<=set(links),sorted(set(dates)-set(links))
 original={};annual={}
 for month in dates:
  url=links[month];b=fetch(o/"raw"/f"{month}.pdf",url,LIST)
  y,pg,rows,status=parse_pdf(b,month);original[month]=y
  if month.endswith("-12"):annual.update({x[0].replace(".","-"):[float(v.replace(",","")) for v in x[1:]] for _,x in rows})
  records.append(dict(month=month,person=y[0],org=y[1],a_person=y[2],a_org=y[3],b_person=y[4],b_org=y[5],source="original_monthly_pdf",status=status))
  audit.append(dict(month=month,type="pdf",url=url,page=pg,sha256=sha(b),status=status))
  pd.DataFrame(records).to_csv(o/"monthly_partial.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);print(month,"pdf",pg,flush=True)
 for month,y in original.items():
  if month in annual:cross.append(dict(month=month,source="original_pdf_vs_december",exact=bool(y==annual[month]),maxdiff=max(abs(a-b) for a,b in zip(y,annual[month])) if np.isfinite(y).all() else None))
 original={};annual={}
 for month in pd.period_range("2022-01","2026-11",freq="M").astype(str):
  s,v,url,h=api(o,month,"stock");b,_,u,k=api(o,month,"all")
  y=[float(s[n]) for n in ("PERSON","ORG","A_PERSON","A_ORG","B_PERSON","B_ORG")];assert min(y)>=0 and y[2]>0 and abs(y[0]-y[2]-y[4])<.002 and abs(y[1]-y[3]-y[5])<.002
  original[month]=y
  if month.endswith("-12") or month=="2026-11":
   for a in v:
    if re.fullmatch(r"20\d\d\.\d\d",a["TERM"]):annual[a["TERM"].replace(".","-")]=[float(a[n]) for n in ("PERSON","ORG","A_PERSON","A_ORG","B_PERSON","B_ORG")]
  cross.append(dict(month=month,source="monthly_a_total_rounded_table",exact=abs(y[2]+y[3]-float(b["A_ACCT"]))<.02,maxdiff=abs(y[2]+y[3]-float(b["A_ACCT"]))))
  records.append(dict(month=month,person=y[0],org=y[1],a_person=y[2],a_org=y[3],b_person=y[4],b_org=y[5],source="same_month_official_api",status="valid"))
  audit.extend([dict(month=month,type="stock_api",url=url,sha256=h),dict(month=month,type="all_api",url=u,sha256=k)])
  pd.DataFrame(records).to_csv(o/"monthly_partial.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);print(month,"api",flush=True)
 for month,y in original.items():
  if month in annual:cross.append(dict(month=month,source="month_api_vs_year_end",exact=bool(y==annual[month]),maxdiff=max(abs(a-b) for a,b in zip(y,annual[month])) if np.isfinite(y).all() else None))
 t=pd.DataFrame(records);assert len(t)==167 and t.month.is_unique;t.to_csv(o/"monthly_accounts.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);c=pd.DataFrame(cross);c.to_csv(o/"crosscheck.csv",index=False)
 proof=dict(months=len(t),valid_months=int(t.a_person.notna().sum()),original_pdf_months=108,same_month_api_months=59,crosscheck=c.groupby("source").exact.agg(["sum","count"]).to_dict("index"),maxdiff=c.groupby("source").maxdiff.max().to_dict(),source_sha=sha((o/"monthly_accounts.csv").read_bytes()),publication="SSE says monthly 15th; use conservative after next month end",definitions="new stock accounts not unique persons; 2015-04 and 2016-10 multi-account policy breaks",historical_revision_caveat=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()



