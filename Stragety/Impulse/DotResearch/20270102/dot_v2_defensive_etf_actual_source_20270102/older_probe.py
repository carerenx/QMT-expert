"""Check bounded disjoint 2025 periods with one gold and one bond fund."""
from pathlib import Path
import argparse,json,sys,socket,time,hashlib
import pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;raw=o/"raw"
 sys.path.insert(0,str(r/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(50);import baostock as bs
 fields="date,time,code,open,high,low,close,volume,amount,adjustflag";M=[];z=bs.login();assert z.error_code=="0"
 try:
  for code in ["sh.511010","sh.518880"]:
   for a,b in [("2025-04-01","2025-04-08"),("2025-07-01","2025-07-08"),("2025-10-08","2025-10-15"),("2025-12-01","2025-12-05")]:
    f=raw/f"{code}_{a}_{b}.csv"
    q=bs.query_history_k_data_plus(code,fields,start_date=a,end_date=b,frequency="5",adjustflag="3");rows=[]
    while q.error_code=="0" and q.next():rows.append(q.get_row_data())
    v=pd.DataFrame(rows,columns=q.fields if q.fields else fields.split(","));v.to_csv(f,index=False);time.sleep(1.5)
    M.append(dict(code=code,start=a,end=b,rows=len(v),error=q.error_code,file=f.name,sha=hashlib.sha256(f.read_bytes()).hexdigest()));(o/"older_probe_manifest.json").write_text(json.dumps(M,indent=2));print(code,a,len(v),flush=True)
 finally:bs.logout()
if __name__=="__main__":main()
