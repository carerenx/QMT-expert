"""Study508: official SSE primary-market outstanding ETF shares, monthly as-of date."""
from pathlib import Path
import argparse,hashlib,json,time,urllib.request,urllib.parse
import pandas as pd
BASE="https://query.sse.com.cn/commonQuery.do"
REF="https://www.sse.com.cn/market/funddata/volumn/etfvolumn/"
CODES=("510300","510500")
def sha(b):return hashlib.sha256(b).hexdigest()
def decode(b):
 t=b.decode("utf-8");return json.loads(t[t.find("{"):t.rfind("}")+1])
def fetch(o,d,page=1,page_size=100):
 f=o/"raw"/f"{d}_{page}_{page_size}.json"
 q={"jsonCallBack":"callback","isPagination":"true","pageHelp.pageSize":page_size,"pageHelp.pageNo":page,"pageHelp.beginPage":page,"pageHelp.cacheSize":1,"pageHelp.endPage":page,"sqlId":"COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L","STAT_DATE":d}
 url=BASE+"?"+urllib.parse.urlencode(q)
 if f.exists():b=f.read_bytes()
 else:
  req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":REF})
  with urllib.request.urlopen(req,timeout=30) as r:
   assert r.status==200;b=r.read()
  f.write_bytes(b);time.sleep(.8)
 j=decode(b);v=j["result"];assert v and all(x["STAT_DATE"]==d for x in v)
 return v,dict(date=d,page=page,page_size=page_size,rows=len(v),sha256=sha(b),url=url)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;(o/"raw").mkdir(parents=True,exist_ok=True)
 cal=pd.read_csv(r/"dot_v2_older_index_valuation_history_20270102"/"calendar.csv",dtype=str);d0=cal[(cal.is_trading_day=="1")&(cal.calendar_date>="2014-12-01")].calendar_date
 nav=pd.read_csv(r/"dot_etf_nav_share_source_20270102"/"nav_daily.csv",usecols=["date"],dtype=str);d1=nav.date.drop_duplicates().sort_values()
 dates=pd.concat([d0,d1],ignore_index=True);md=dates.groupby(dates.str[:7]).max().tolist();assert len(md)==145 and md[0]=="2014-12-31" and md[-1]=="2026-12-31"
 records=[];audit=[];check=[]
 for i,d in enumerate(md):
  a,k=fetch(o,d);audit.append(k);b=[x for x in a if x["SEC_CODE"] in CODES]
  if len(b)!=2:
   for page in range(2,8):
    a,k=fetch(o,d,page);audit.append(k);b.extend(x for x in a if x["SEC_CODE"] in CODES)
    if len(b)==2:break
  assert len(b)==2 and len({v["SEC_CODE"] for v in b})==2 and all(float(v["TOT_VOL"])>0 for v in b)
  records.extend(dict(date=d,code=x["SEC_CODE"],shares_10k=float(x["TOT_VOL"])) for x in b)
  pd.DataFrame(records).to_csv(o/"shares_partial.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
  if i%12==0:print(i+1,len(md),d,flush=True)
  # Separate normal displayed page size 25 in January every year, require equality where target appears.
  if i%12==1:
   got=[]
   for page in range(1,5):
    u,k=fetch(o,d,page,25);audit.append(k);got.extend(x for x in u if x["SEC_CODE"] in CODES)
    if len(got)==2:break
   assert len(got)==2
   for x in b:assert any(x["SEC_CODE"]==y["SEC_CODE"] and float(x["TOT_VOL"])==float(y["TOT_VOL"]) for y in got)
   check.append(dict(date=d,kind="normal_page25_vs_page100",exact=True))
 for d in ("2020-02-06","2024-10-08","2026-12-31"):
  a,k=fetch(o,d);audit.append(k);old=decode((r/"dot_etf_nav_share_source_20270102"/f"sse_shares_{d}.json").read_bytes())["result"]
  x={v["SEC_CODE"]:float(v["TOT_VOL"]) for v in a if v["SEC_CODE"] in CODES};y={v["SEC_CODE"]:float(v["TOT_VOL"]) for v in old if v["SEC_CODE"] in CODES};assert x==y and len(x)==2
  check.append(dict(date=d,kind="prior_local_same_source_exact",exact=True))
 out=pd.DataFrame(records);assert not out.duplicated(["date","code"]).any() and len(out)==290;out.to_csv(o/"shares_monthly.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(check).to_csv(o/"source_checks.csv",index=False)
 proof=dict(dates=len(md),rows=len(out),first=md[0],last=md[-1],checks=len(check),shares_units="10,000 fund units",known="after asof date; intraday publication unproven, conservatively signal following equity day",source_sha=sha((o/"shares_monthly.csv").read_bytes()),same_provider_repeated_not_original_vintage=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()
