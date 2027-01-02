"""Study500: independently timed 2012-19 monthly history via normal BaoStock public APIs."""
from pathlib import Path
import argparse,sys,socket,time,hashlib,json
import pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args();r=a.root;o=a.out;raw=o/"raw";raw.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(r/"dot_baostock_status_20270102"/"lib"));socket.setdefaulttimeout(55);import baostock as bs
 log=bs.login();assert log.error_code=="0",log.error_msg
 audit=[];records=[]
 def recv(rs):
  assert rs.error_code=="0",(rs.error_code,rs.error_msg)
  rows=[]
  while rs.error_code=="0" and rs.next():rows.append(rs.get_row_data())
  assert rs.error_code=="0",(rs.error_code,rs.error_msg)
  return pd.DataFrame(rows,columns=rs.fields)
 try:
  cal=recv(bs.query_trade_dates(start_date="2012-12-01",end_date="2019-12-31"));assert set(cal.columns)>={"calendar_date","is_trading_day"};cal.to_csv(o/"calendar.csv",index=False)
  dates=cal[cal.is_trading_day=="1"].calendar_date
  ds=dates.groupby(dates.str[:7]).max().tolist();assert len(ds)==85
  t=pd.read_csv(r/"dot_v2_older_independent_source_20270102"/"sh.510300_d_2015-01-01.csv");old=t[(t.date>="2015-01-01")&(t.date<="2019-12-31")].date
  assert set(old)==set(dates[dates>="2015-01-01"])
  fns={"hs300":bs.query_hs300_stocks,"zz500":bs.query_zz500_stocks,"valuation":bs.query_daily_history_k_AStock}
  for j,d in enumerate(ds):
   for name,f in fns.items():
    file=raw/(name+"_"+d+".csv")
    if file.exists():v=pd.read_csv(file,dtype=str)
    else:
     v=recv(f(date=d));v.to_csv(file,index=False);time.sleep(1.5)
    if name=="valuation":
     assert len(v)>=2000 and v.date.nunique()==1 and v.date.iloc[0]==d and v.code.is_unique
     valid=True;update=d
    else:
     assert len(v)>0 and v.code.is_unique and v.updateDate.nunique()==1 and v.updateDate.iloc[0]<=d
     valid=len(v)==(300 if name=="hs300" else 500);update=v.updateDate.iloc[0]
    audit.append(dict(type=name,date=d,rows=len(v),valid=bool(valid),update=update,sha256=sha(file)))
    pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
   print("complete",j+1,len(ds),d,flush=True)
 finally:
  bs.logout()
 proof=dict(months=len(ds),requests=len(audit),valid_membership=sum(x["valid"] for x in audit if x["type"]!="valuation"),membership_requests=sum(x["type"]!="valuation" for x in audit),all_calendar_2015_19_matches_independent_ETF=True,archive_retrieved_current_not_original_vintage=True,source_doc="https://baostock.com/mainContent?file=pythonAPI.md")
 assert len(audit)==3*len(ds)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()
