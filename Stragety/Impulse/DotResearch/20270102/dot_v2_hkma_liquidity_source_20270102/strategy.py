"""Study529: HKMA daily aggregate balance and funding rates, separate official endpoint reconciliation."""
from pathlib import Path
import argparse,hashlib,json,time,urllib.request,urllib.parse
import pandas as pd,numpy as np
BASE="https://api.hkma.gov.hk/public/market-data-and-statistics/"
SETS={
"daily":("daily-monetary-statistics/daily-figures-interbank-liquidity","end_of_date","end_of_date,disc_win_base_rate,hibor_overnight,hibor_fixing_1m,opening_balance,closing_balance",{}),
"fixing":("monthly-statistical-bulletin/er-ir/hk-interbank-ir-daily","end_of_day","end_of_day,ir_overnight,ir_1m",{"segment":"hibor.fixing"}),
"market":("monthly-statistical-bulletin/monetary-operation/market-operation-daily","end_of_day","end_of_day,closing_balance",{})}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def request(url,p):
 if not p.exists():
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=40) as r:b=r.read();assert r.status==200
  p.write_bytes(b);time.sleep(.2)
 j=json.loads(p.read_bytes());assert j["header"]["success"] is True,j["header"];a=j["result"]["records"];assert j["result"]["datasize"]==len(a)
 return a
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);o=p.parse_args().out;(o/"raw").mkdir(parents=True,exist_ok=True);audit=[];tables={}
 for name,(path,date,fields,extra) in SETS.items():
  rows=[]
  for offset in range(0,7000,1000):
   params=dict(choose=date,**{"from":"2013-01-01","to":"2026-12-31"},sortby=date,sortorder="asc",pagesize=1000,offset=offset,fields=fields,**extra);u=BASE+path+"?"+urllib.parse.urlencode(params);f=o/"raw"/f"{name}_{offset}.json"
   a=request(u,f);audit.append(dict(dataset=name,offset=offset,rows=len(a),first=a[0][date] if a else "",last=a[-1][date] if a else "",url=u,sha256=sha(f)))
   rows+=a
   if len(a)<1000:break
  d=pd.DataFrame(rows).rename(columns={date:"date"})
  assert d.date.is_unique and d.date.is_monotonic_increasing and d.date.min()>="2013-01-01" and d.date.max()<="2026-12-31" and d.date.max()>=("2026-12-30" if name=="daily" else "2026-11-30"),name
  tables[name]=d.set_index("date");print(name,len(d),d.date.min(),d.date.max(),flush=True)
 D=tables["daily"].join(tables["fixing"],how="outer").join(tables["market"].rename(columns={"closing_balance":"market_close"}),how="outer").sort_index()
 for c in D.columns:D[c]=pd.to_numeric(D[c],errors="coerce")
 D["rate_match"]=(D.hibor_fixing_1m-D.ir_1m).abs()<=.00001
 D["balance_match"]=(D.closing_balance-D.market_close).abs()<=1
 D["valid"]=D.rate_match&D.balance_match&D.disc_win_base_rate.notna()&(D.closing_balance>0)
 # Keep unmatched records in audit and fail closed on all uncorroborated dates.
 D.to_csv(o/"daily_audit_local.csv");D[["disc_win_base_rate","hibor_fixing_1m","closing_balance","valid"]].to_csv(o/"liquidity_local.csv")
 pd.DataFrame(audit).to_csv(o/"manifest.csv",index=False)
 checks=dict(dates=len(D),main_rows=len(tables["daily"]),fixing_rows=len(tables["fixing"]),market_rows=len(tables["market"]),rate_intersection=int((D.hibor_fixing_1m.notna()&D.ir_1m.notna()).sum()),rate_exact_tolerance=int(D.rate_match.sum()),balance_intersection=int((D.closing_balance.notna()&D.market_close.notna()).sum()),balance_tolerance=int(D.balance_match.sum()),valid=int(D.valid.sum()),first_valid=D[D.valid].index[0],last_valid=D[D.valid].index[-1],max_rate_diff=float((D.hibor_fixing_1m-D.ir_1m).abs().max()),max_balance_diff=float((D.closing_balance-D.market_close).abs().max()),data_sha=sha(o/"liquidity_local.csv"),historical_vintage_caveat=True,forecast_fields_excluded=True,overnight_quotes_not_fixing=True)
 (o/"proof.json").write_text(json.dumps(checks,indent=2));print(checks)
if __name__=="__main__":main()

