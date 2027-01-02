"""Audit contemporaneous PMI publication vintage and adjacent-month repeats.
Never use a later table value as an earlier historical signal."""
import argparse,hashlib,importlib.util,json,re
from pathlib import Path
from lxml import html
import pandas as pd,numpy as np
def module(p):
 s=importlib.util.spec_from_file_location("fetch",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;f=module(o/"fetch.py")
 V=pd.read_csv(o/"vintage.csv").sort_values("month");assert len(V)==86 and V.month.tolist()==pd.period_range("2019-11","2026-12",freq="M").astype(str).tolist()
 C=pd.read_csv(o/"candidate_records.csv");checks=[];adj=[]
 for r in V.itertuples():
  b=(o/"raw"/r.raw_file).read_bytes();assert hashlib.sha256(b).hexdigest()==r.sha256
  z=f.parse(b,r.month,r.url);assert z["release_date"]==r.release_date
  for key in ("pmi","new_orders","raw_inventory","finished_inventory","nonmfg_activity","nonmfg_orders"):assert z[key]==getattr(r,key)
  d=html.fromstring(f.decode(b));T=[]
  for t in d.xpath("//table"):
   w=[[f.clean(td.text_content()) for td in tr.xpath("./td|./th")] for tr in t.xpath(".//tr")]
   if any(x and re.fullmatch(r"\d{4}年\d{1,2}月",x[0]) for x in w):T.append(w)
  h0=next([x.replace("指数","") for x in row] for row in T[0] if "新订单" in row and "供应商配送时间" in row)
  assert h0==["生产","新订单","原材料库存","从业人员","供应商配送时间"],(r.month,h0)
  h1=next([x.replace("指数","") for x in row if x] for row in T[1] if "产成品库存" in row)
  assert h1[:7]==["新出口订单","进口","采购量","主要原材料购进价格","出厂价格","产成品库存","在手订单"],(r.month,h1)
  h2=next([x.replace("指数","") for x in row if x] for row in T[2] if "商务活动" in row and "新订单" in row)
  assert h2[:5]==["商务活动","新订单","投入品价格","销售价格","从业人员"],(r.month,h2)
  previous=str(pd.Period(r.month)-1)
  if previous in set(V.month):
   yy,mm=map(int,previous.split("-"));tag=f"{yy}年{mm}月";rows=[]
   for t in T[:3]:
    q=[row for row in t if row and row[0]==tag];assert len(q)==1,(r.month,tag);rows.append(q[0])
   prev=V[V.month==previous].iloc[0]
   for field,value in [("pmi",rows[0][1]),("new_orders",rows[0][3]),("raw_inventory",rows[0][4]),("finished_inventory",rows[1][6]),("nonmfg_activity",rows[2][1]),("nonmfg_orders",rows[2][2])]:
    adj.append(dict(month=previous,next_release=r.release_date,field=field,first=float(prev[field]),next_print=float(value),same=float(prev[field])==float(value)))
  checks.append(dict(month=r.month,release_date=r.release_date,source_sha=r.sha256,source=r.url,pages=r.matched_pages,header_order=True,prior_table_never_used_as_signal=True))
 A=pd.DataFrame(adj);Q=pd.DataFrame(checks);A.to_csv(o/"adjacent_vintage_check.csv",index=False);Q.to_csv(o/"descriptor_audit.csv",index=False)
 proof=dict(months=len(V),target_months=84,warmup=2,valid_first_release_dates=int(V.release_date.notna().sum()),same_official_duplicate_months=int((V.matched_pages>=2).sum()),candidate_records=len(C),adjacent_cells=len(A),adjacent_equal=int(A.same.sum()),adjacent_different=int((~A.same).sum()),vintage_sha=hashlib.sha256((o/"vintage.csv").read_bytes()).hexdigest(),all_headers_verified=True)
 (o/"vintage_proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(A[~A.same].to_string(index=False))
if __name__=="__main__":main()

