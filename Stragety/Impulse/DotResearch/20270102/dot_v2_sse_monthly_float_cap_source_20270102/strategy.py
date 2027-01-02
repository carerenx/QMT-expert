"""Study519: original SSE tradable market capitalization, same scope as study517."""
from pathlib import Path
import argparse,hashlib,json,re,importlib.util
import numpy as np,pandas as pd,pypdfium2 as pdf
def sha(b):return hashlib.sha256(b).hexdigest()
def pdfrow(b,month):
 d=pdf.PdfDocument(b)
 try:
  for i in range(4,min(14,len(d))):
   p=d[i];t=p.get_textpage().get_text_range();p.close()
   if 'Monthly Overview' not in t or 'Trading Value' not in t:continue
   caps=[]
   for label in ('Total Market Capitalization','Tradable Market Capitalization'):
    z=re.search(label+r"\s*\u4ebf\s*\u5143\s*([^\r\n]+)",t)
    if not z:break
    s=re.sub(r"(?<=\d)\.\s+(?=\d{2}\b)",".",z.group(1))
    a=[float(x.replace(",","")) for x in re.findall(r"\d+(?:[,\d]*)(?:\.\d+)?",s)]
    if len(a)<4:break
    star="Star_Market" in t[:t.index("Trading Value")] or "STAR" in t[:t.index("Trading Value")]
    if month>="2019-07":assert star,(month,s)
    caps.append((a[1],a[3] if star else 0.))
   if len(caps)==2:return i+1,caps
 finally:d.close()
 raise ValueError(month)
def api(b,month):
 t=b.decode("utf-8");v=json.loads(t[t.find("{"):t.rfind("}")+1])["result"];assert v and all(x["TRADE_DATE"][:6]==month.replace("-","") for x in v)
 q={x["PRODUCT_CODE"]:(float(x["TOTAL_VALUE"]),float(x["NEGO_VALUE"])) for x in v if x["PRODUCT_CODE"] in ("01","03")}
 assert "01" in q and (month<"2019-07" or "03" in q)
 return [tuple(q.get(k,(0.,0.))[i] for k in ("01","03")) for i in range(2)]
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 s=r/"dot_v2_sse_new_account_source_20270102";v=r/"dot_v2_sse_monthly_a_turnover_source_20270102"
 idx=pd.read_csv(s/"index.csv").set_index("month").url.to_dict();au=pd.read_csv(v/"source_audit.csv")
 R=[];A=[];C=[]
 for month in pd.period_range("2013-01","2026-11",freq="M").astype(str):
  if month<"2022-01":
   b=(s/"raw"/(month+".pdf")).read_bytes();page,y=pdfrow(b,month);kind="original_monthly_pdf";A.append(dict(month=month,kind=kind,page=page,url=idx[month],sha256=sha(b)))
   if month=="2021-12":
    f=(v/"raw"/(month+".json")).read_bytes();a1=api(f,month);assert np.max(np.abs(np.array(y)-np.array(a1)))<.05,(month,y,a1);C.append(dict(month=month,pdf_total=sum(y[0]),api_total=sum(a1[0]),pdf_float=sum(y[1]),api_float=sum(a1[1]),max_abs_diff=float(np.max(np.abs(np.array(y)-np.array(a1))))))
  else:
   b=(v/"raw"/(month+".json")).read_bytes();y=api(b,month);kind="same_month_official_api";u=au[(au.month==month)&(au.type=="api")].iloc[0];assert u.sha256==sha(b);A.append(dict(month=month,kind=kind,url=u.url,sha256=sha(b)))
  total,fl=y;assert 0<sum(fl)<=sum(total) and all(0<=f<=t for f,t in zip(fl,total)),(month,y)
  R.append(dict(month=month,main_total=total[0],star_total=total[1],a_total=sum(total),main_tradable=fl[0],star_tradable=fl[1],a_tradable=sum(fl),source=kind))
  print(month,sum(fl),flush=True)
 t=pd.DataFrame(R);assert len(t)==167 and t.month.is_unique;t.to_csv(o/"monthly_float_cap.csv",index=False);pd.DataFrame(A).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(C).to_csv(o/"crosscheck.csv",index=False)
 proof=dict(months=len(t),pdf_months=108,api_months=59,crosscheck=C,source_sha=sha((o/"monthly_float_cap.csv").read_bytes()),scope="main A plus STAR, excludes B and preferred",units="100 million CNY",not_free_float_adjusted_index_weight=True,publication="next month-end conservative");(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

