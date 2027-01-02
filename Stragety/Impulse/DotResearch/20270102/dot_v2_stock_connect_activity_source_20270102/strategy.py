"""Study527 source only: official Northbound Shanghai/Shenzhen quarterly activity with public monthly corroboration."""
from pathlib import Path
import argparse,concurrent.futures,hashlib,json,urllib.request,urllib.parse
import pandas as pd,numpy as np
CSD="https://www.censtatd.gov.hk/api/get.php?id=340-95005&lang=en&full_series=1"
HKEX="https://www.hkex.com.hk/eng/csm/MonthlyStat/data_tab_monthly_{ym}e.js"
REF="https://www.hkex.com.hk/Mutual-Market/Stock-Connect/Statistics/Historical-Monthly?sc_lang=en"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(url,p,ref=None):
 if p.exists():return
 h={"User-Agent":"Mozilla/5.0","Accept":"*/*"}
 if ref:h["Referer"]=ref
 with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=25) as r:b=r.read();assert r.status==200 and len(b)>1000
 p.write_bytes(b)
def monthly(m,o):
 ym=m.replace("-","");f=o/"raw"/(ym+".js");url=HKEX.format(ym=ym);fetch(url,f,REF)
 s=f.read_text(encoding="utf-8-sig");x=json.JSONDecoder().raw_decode(s[s.index("["):])[0];assert set(z["market"] for z in x)=={"SSE Northbound","SZSE Northbound","SSE Southbound","SZSE Southbound"} and all(z["month"]==m for z in x)
 result=dict(month=m,source=url,sha256=sha(f))
 for z in x:
  code,direction=z["market"].split()
  if direction!="Northbound":continue
  table=z["content"][0]["table"];headers=table["schema"][0]
  trs=table["tr"];assert len(trs)==len(headers)+1 and "Total Turnover" in headers
  def val(name):
   i=headers.index(name)+1
   return float(trs[i]["td"][0][0].replace(",",""))
  result[code.lower()+"_total_rmb_mil"]=val("Total Turnover")
  result[code.lower()+"_avg_rmb_mil"]=val("Avg Daily Turnover")
  result[code.lower()+"_etf_rmb_mil"]=val("ETF Turnover")
  assert result[code.lower()+"_total_rmb_mil"]>=result[code.lower()+"_etf_rmb_mil"]>=0
 return result
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);o=p.parse_args().out;(o/"raw").mkdir(parents=True,exist_ok=True)
 f=o/"raw"/"censtatd.json";fetch(CSD,f);j=json.loads(f.read_bytes());assert j["header"]["status"]["code"]==0
 d=pd.DataFrame(j["dataSet"]);assert len(d)==j["header"]["count"]["noOfRecords"]
 # The C&SD dictionary explicitly labels TURNOVER/AVG_DAILY_TURNOVER Northbound, RMB billion; BUY/SELL are Southbound HKD and excluded here.
 types=["TURNOVER_SSE","TURNOVER_SZSE","AVG_DAILY_TURNOVER_SSE","AVG_DAILY_TURNOVER_SZSE"]
 q=d[(d.freq=="Q")&d.sv.isin(types)].copy();assert (q.svDesc=="RMB billion").all() and not q.duplicated(["period","sv"]).any()
 q["figure"]=pd.to_numeric(q.figure,errors="coerce")
 t=q.pivot(index="period",columns="sv",values="figure").sort_index()
 for c in types:assert (t[c].dropna()>0).all()
 t=t.rename(columns={"TURNOVER_SSE":"sse_total","TURNOVER_SZSE":"szse_total","AVG_DAILY_TURNOVER_SSE":"sse_avg","AVG_DAILY_TURNOVER_SZSE":"szse_avg"})
 t["quarter"]=pd.PeriodIndex(pd.to_datetime(t.index,format="%Y%m"),freq="Q").astype(str);t["month"]=t.index.str[:4]+"-"+t.index.str[4:]
 t["both_valid"]=t[["sse_avg","szse_avg"]].notna().all(axis=1)
 t.to_csv(o/"quarterly_local.csv",index=False)
 months=pd.period_range("2025-12","2026-11",freq="M").astype(str);R=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
  for z in ex.map(lambda m:monthly(m,o),months):R.append(z);print(z["month"],flush=True)
 M=pd.DataFrame(R);M.to_csv(o/"monthly_audit_local.csv",index=False)
 M["quarter"]=pd.PeriodIndex(M.month,freq="M").asfreq("Q").astype(str)
 checks=[]
 for k,g in M.groupby("quarter"):
  if len(g)!=3 or k not in set(t.quarter):continue
  row=t[t.quarter==k].iloc[0]
  for s in ["sse","szse"]:
   actual=g[s+"_total_rmb_mil"].sum()/1000;etf=g[s+"_etf_rmb_mil"].sum()/1000;official=row[s+"_total"]
   checks.append(dict(quarter=k,exchange=s,hkex_total=actual,etf_component=etf,gov_total=official,delta_total=actual-official,delta_excluding_etf=actual-etf-official))
 C=pd.DataFrame(checks);C.to_csv(o/"quarter_check.csv",index=False)
 proof=dict(quarters=len(t),valid_both=int(t.both_valid.sum()),first=t[t.both_valid].quarter.iloc[0],last=t[t.both_valid].quarter.iloc[-1],monthly=len(M),checks=len(C),max_total_diff=float(C.delta_total.abs().max()),max_ex_etf_diff=float(C.delta_excluding_etf.abs().max()),source_sha=sha(f),quarters_sha=sha(o/"quarterly_local.csv"),publication_vintage_caveat=True,activity_not_net_flow=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof,flush=True)
if __name__=="__main__":main()

