"""Probe actual raw 5-minute histories of four defensive ETFs. No extrapolation."""
from pathlib import Path
import argparse,json,sys,socket,time,hashlib
import pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 sys.path.insert(0,str(r/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(55);import baostock as bs
 codes=["sh.511010","sh.511260","sh.518880","sz.159934"];windows=[("2026-12-01","2026-12-04"),("2026-08-07","2026-08-14"),("2025-01-02","2025-01-10"),("2020-07-01","2020-07-10")]
 fields="date,time,code,open,high,low,close,volume,amount,adjustflag";m=[]
 lg=bs.login();assert lg.error_code=="0"
 try:
  for c in codes:
   for start,end in windows:
    f=raw/f"{c}_{start}_{end}.csv"
    if f.exists():z=pd.read_csv(f,dtype={"time":str,"code":str});err="cached";msg=""
    else:
      q=bs.query_history_k_data_plus(c,fields,start_date=start,end_date=end,frequency="5",adjustflag="3");rows=[]
      while q.error_code=="0" and q.next():rows.append(q.get_row_data())
      err=q.error_code;msg=q.error_msg;z=pd.DataFrame(rows,columns=q.fields if q.fields else fields.split(","))
      z.to_csv(f,index=False);time.sleep(1.5)
    d=dict(code=c,start=start,end=end,rows=len(z),days=int(z.date.nunique()) if len(z) else 0,error=err,message=msg,file=f.name,sha=hashlib.sha256(f.read_bytes()).hexdigest())
    m.append(d);(o/"probe_manifest.json").write_text(json.dumps(m,indent=2));print(d,flush=True)
 finally:bs.logout()
if __name__=="__main__":main()
