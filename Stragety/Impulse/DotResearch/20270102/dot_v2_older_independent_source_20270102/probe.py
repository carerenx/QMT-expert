"""Probe actually available historical unadjusted public BaoStock daily/5m ETF data."""
from pathlib import Path
import argparse,sys,socket,hashlib,json,time
import pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True)
 sys.path.insert(0,str(a.root/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(40);import baostock as bs
 lg=bs.login();assert lg.error_code=="0"
 m=[]
 try:
  for c in ("sh.510050","sh.510300","sh.510500","sh.510210","sz.159915"):
   for frequency,start,end,fields in [("d","2015-01-01","2020-06-30","date,code,open,high,low,close,volume,amount,adjustflag"),("5","2015-06-15","2015-07-03","date,time,code,open,high,low,close,volume,amount,adjustflag"),("5","2018-10-08","2018-10-26","date,time,code,open,high,low,close,volume,amount,adjustflag")]:
    try:
     q=bs.query_history_k_data_plus(c,fields,start_date=start,end_date=end,frequency=frequency,adjustflag="3");r=[]
     while q.error_code=="0" and q.next():r.append(q.get_row_data())
     f=a.out/(c+"_"+frequency+"_"+start+".csv");pd.DataFrame(r,columns=q.fields).to_csv(f,index=False)
     x=dict(code=c,frequency=frequency,start=start,end=end,rows=len(r),status=q.error_code,message=q.error_msg,file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    except Exception as e:x=dict(code=c,frequency=frequency,start=start,end=end,error=str(e))
    m.append(x);(a.out/"baostock_probe.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf8");print(x,flush=True);time.sleep(1.5)
 finally:bs.logout()
if __name__=="__main__":main()



