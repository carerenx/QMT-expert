"""Study517: SSE A-share monthly secondary-market turnover for IPO supply ratio."""
from pathlib import Path
import argparse,hashlib,json,re,time,urllib.request,urllib.parse
import numpy as np,pandas as pd,pypdfium2 as pdf
URL="https://query.sse.com.cn/commonQuery.do";REF="https://www.sse.com.cn/market/stockdata/overview/monthly/"
def sha(b):return hashlib.sha256(b).hexdigest()
def pdfrow(b,month):
 d=pdf.PdfDocument(b)
 for i in range(4,min(14,len(d))):
  p=d[i];t=p.get_textpage().get_text_range();p.close()
  if "Monthly Overview" not in t or "Trading Value" not in t:continue
  z=re.search(r"Trading Value\s*\u4ebf\s*\u5143\s*([^\r\n]+)",t)
  if not z:continue
  s=z.group(1)
  s=re.sub(r"(?<=\d)\.\s+(?=\d{2}\b)",".",s)
  a=[float(x.replace(",","")) for x in re.findall(r"\d+(?:[,\d]*)(?:\.\d+)?",s)]
  if len(a)<4:continue
  # Total, A or Main Board A, B or Main Board B, then STAR when introduced.
  star="Star_Market" in t[:t.index("Trading Value")] or "STAR" in t[:t.index("Trading Value")]
  if month>="2019-07":assert star,(month,s)
  y=(a[1],a[3] if star else 0.);d.close();return i+1,y
 d.close();raise ValueError(month)
def api(o,month):
 p=o/"raw"/(month+".json");query=urllib.parse.urlencode(dict(jsonCallBack="callback",sqlId="COMMON_SSE_SJ_GPSJ_CJGK_MYGK_C",PRODUCT_CODE="01,02,03,11,17",type="inParams",SEARCH_DATE=month));url=URL+"?"+query
 if p.exists():b=p.read_bytes()
 else:
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":REF}),timeout=30) as r:assert r.status==200;b=r.read()
  p.write_bytes(b);time.sleep(.5)
 t=b.decode("utf-8");v=json.loads(t[t.find("{"):t.rfind("}")+1])["result"];assert v and all(x["TRADE_DATE"][:6]==month.replace("-","") for x in v)
 q={x["PRODUCT_CODE"]:float(x["TRADE_AMT"]) for x in v if x["PRODUCT_CODE"] in ("01","03") and x["TRADE_AMT"] not in ("-","")}
 assert "01" in q and (month<"2019-07" or "03" in q);return (q["01"],q.get("03",0.)),url,sha(b)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;(o/"raw").mkdir(parents=True,exist_ok=True)
 src=r/"dot_v2_sse_new_account_source_20270102";idx=pd.read_csv(src/"index.csv").set_index("month").url.to_dict();R=[];A=[];C=[]
 for month in pd.period_range("2013-01","2026-11",freq="M").astype(str):
  if month<"2021-01":
   f=src/"raw"/(month+".pdf")
   for _ in range(120):
    if f.exists():break
    time.sleep(2)
   b=f.read_bytes();pg,y=pdfrow(b,month);R.append(dict(month=month,main_turnover=y[0],star_turnover=y[1],a_turnover=sum(y),source="original_monthly_pdf"));A.append(dict(month=month,type="pdf",page=pg,url=idx[month],sha256=sha(b)))
   if month.endswith("-12") or month=="2019-07":
    x,u,h=api(o,month);A.append(dict(month=month,type="api_crosscheck",url=u,sha256=h));C.append(dict(month=month,pdf_total=sum(y),api_total=sum(x),difference=sum(x)-sum(y),rounding_agree=abs(sum(x)-sum(y))<.03))
  else:
   y,u,h=api(o,month);R.append(dict(month=month,main_turnover=y[0],star_turnover=y[1],a_turnover=sum(y),source="same_month_api"));A.append(dict(month=month,type="api",url=u,sha256=h))
  pd.DataFrame(R).to_csv(o/"monthly_partial.csv",index=False);pd.DataFrame(A).to_csv(o/"source_audit.csv",index=False);print(month,R[-1]["a_turnover"],flush=True)
 t=pd.DataFrame(R);assert len(t)==167 and t.month.is_unique and (t.a_turnover>0).all();t.to_csv(o/"monthly_turnover.csv",index=False);c=pd.DataFrame(C);c.to_csv(o/"crosscheck.csv",index=False)
 proof=dict(months=len(t),rounding_checks=len(c),rounding_agree=int(c.rounding_agree.sum()),max_abs_diff=c.difference.abs().max(),source_sha=sha((o/"monthly_turnover.csv").read_bytes()),units="100 million CNY",scope="SSE ordinary A-share main plus STAR, no B share/preferred",publication="next month-end conservative")
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

