"""Study516: public SSE monthly IPO issuance supply, old original PDFs and modern API."""
from pathlib import Path
import argparse,hashlib,json,urllib.parse,urllib.request,time,re
import pandas as pd,pypdfium2 as pdf
URL="https://query.sse.com.cn/commonQuery.do"
REF="https://www.sse.com.cn/market/stockdata/raise/overview/"
def sha(b):return hashlib.sha256(b).hexdigest()
def pdfrow(b):
 d=pdf.PdfDocument(b);found=[]
 for i in range(15,min(50,len(d))):
  p=d[i];t=p.get_textpage().get_text_range();p.close()
  if "Capital Raising" not in t or "\u5e02\u573a\u7b79\u8d44\u989d\u7edf\u8ba1" not in t:continue
  for line in t.splitlines():
   line=re.sub(r"(?<=\d)\.\s+(?=\d{2}\b)",".",line)
   if "\u9996\u6b21\u53d1\u884c" in line or "\u516c\u5f00\u53d1\u884c" in line:
    a=re.findall(r"\d+(?:[,\d]*)(?:\.\d+)?",line);a=[float(x.replace(",","")) for x in a]
    if len(a)==4:found.append((i+1,a[0],a[2],0.,a[2]))
    elif len(a)==8:found.append((i+1,a[0]+a[1],a[4],a[5],a[4]+a[5]))
  if found:break
 d.close();assert found
 # Ordinary stock row is first displayed before B/ preferred categories. Old A row; no B or preferred added.
 return found[0]
def api(o,month):
 f=o/"raw"/(month+("_old" if month<"2022-01" else "_new")+".json");q=urllib.parse.urlencode(dict(jsonCallBack="callback",sqlId="COMMON_SSE_SJ_GPSJ_MJZJ_GK_C" if month<"2022-01" else "COMMON_SSE_SJ_GPSJ_MJZJ_ZJGK_C",searchDate=month,SEARCH_DATE=month));url=URL+"?"+q
 if f.exists():b=f.read_bytes()
 else:
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":REF}),timeout=30) as r:assert r.status==200;b=r.read()
  f.write_bytes(b);time.sleep(.6)
 t=b.decode("utf-8");j=json.loads(t[t.find("{"):t.rfind("}")+1]);v=j["result"];assert v and all(str(x.get("TRADE_DATE",x.get("TX_MONTH",""))).replace("-","")[:6]==month.replace("-","") for x in v)
 if month<"2022-01":
  a=[x for x in v if x["PRODUCT_TYPE"].strip() in ("\u666e\u901a\u80a1","\u80a1\u7968") and x["CAP_RAISE_METHOD_NEW"].strip()=="\u9996\u53d1\u516c\u5f00\u53d1\u884c"];assert len(a)==1;a=a[0];return (float(a["MONTH_COM_CNT"]),float(a["MONTH_MAIN_BOARD_ISS_AMT"]),float(a["MONTH_INNOVATION_BOARD_ISS_AMT"]),float(a["MONTH_ISS_AMT"])),url,sha(b)
 selected=[x for x in v if x["SEC_TYPE"]=="\u80a1\u7968" and x["RAISING_FORM"]=="\u9996\u53d1\uff1a\u516c\u5f00\u53d1\u884c"];assert len(selected)==1,(month,[(x["SEC_TYPE"],x["RAISING_FORM"]) for x in v]);a=selected[0]
 def n(x):return 0. if x=="-" else float(x)
 y=(n(a["MONTH_COM_CNT"]),n(a["M_MAIN_RAISED_AMT"]),n(a["M_STAR_RAISED_AMT"]),n(a["MONTH_ISS_AMT"]));assert abs(y[1]+y[2]-y[3])<.05 and min(y)>=0
 return y,url,sha(b)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;(o/"raw").mkdir(parents=True,exist_ok=True)
 src=r/"dot_v2_sse_new_account_source_20270102";idx=pd.read_csv(src/"index.csv").set_index("month").url.to_dict()
 R=[];A=[];C=[]
 for month in pd.period_range("2013-01","2026-11",freq="M").astype(str):
  if month<"2022-01":
   f=src/"raw"/(month+".pdf")
   if not f.exists():
    # Wait for independent shared archive collector, not duplicate download.
    for _ in range(120):
     if f.exists():break
     time.sleep(2)
   b=f.read_bytes();page,ct,main,star,total=pdfrow(b);R.append(dict(month=month,ipo_count=ct,ipo_main=main,ipo_star=star,ipo_total=total,source="original_monthly_pdf"));A.append(dict(month=month,type="pdf",page=page,url=idx[month],sha256=sha(b)))
   if "2019-07"<=month<="2020-12":
    y,url,h=api(o,month);A.append(dict(month=month,type="api_crosscheck",url=url,sha256=h));C.append(dict(month=month,pdf_total=total,api_total=y[3],difference=y[3]-total,rounding_agree=abs(y[3]-total)<.03))
  else:
   y,url,h=api(o,month);R.append(dict(month=month,ipo_count=y[0],ipo_main=y[1],ipo_star=y[2],ipo_total=y[3],source="same_month_official_api"));A.append(dict(month=month,type="api",url=url,sha256=h))
  pd.DataFrame(R).to_csv(o/"monthly_partial.csv",index=False);pd.DataFrame(A).to_csv(o/"source_audit.csv",index=False);print(month,R[-1]["ipo_total"],flush=True)
 t=pd.DataFrame(R);assert len(t)==167 and t.month.is_unique;assert (t.ipo_total>=0).all();t.to_csv(o/"monthly_ipo.csv",index=False);c=pd.DataFrame(C);c.to_csv(o/"overlap.csv",index=False)
 proof=dict(months=len(t),pdf_months=108,api_months=59,overlap=len(c),rounding_agree=int(c.rounding_agree.sum()),max_abs_diff=c.difference.abs().max(),source_sha=sha((o/"monthly_ipo.csv").read_bytes()),units="100 million CNY",definition="IPO public offering (stock A or ordinary stock), exclude preferred, bond, convertibles, allotment and oversell modern API",scope_SSE_not_all_China=True,publication="conservative next month-end",archive_revision_caveat=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()


