"""Hash-verified public actual historical A-share daily snapshots, resumable."""
import argparse,json,hashlib,time,socket,sys
from pathlib import Path
import pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 q=r/"dot_v2_older_independent_source_20270102";a0=pd.read_csv(q/"510300_daily.csv");b=pd.read_csv(q/"sh.510300_d_2015-01-01.csv");a0=a0[(a0.date>="2018-01-01")&(a0.date<"2020-01-01")];b=b[(b.date>="2018-01-01")&(b.date<"2020-01-01")];assert a0.date.tolist()==b.date.tolist() and (abs(a0.close.to_numpy()-b.close.to_numpy())<.00051).all();D=a0.date.tolist()
 # Recent first restores the primary 2020 research window earliest.
 order=list(reversed(D));(o/"calendar.json").write_text(json.dumps(dict(dates=D,count=len(D),first=D[0],last=D[-1]),indent=2))
 fields=["date","code","open","high","low","close","preclose","tradestatus","isST","volume","amount","turn"]
 sys.path.insert(0,str(r/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(60);import baostock as bs
 M=[];logged=False
 try:
  for dd in order:
    f=raw/(dd+".csv")
    if not f.exists():
      if not logged:z=bs.login();assert z.error_code=="0";logged=True
      z=bs.query_daily_history_k_AStock(date=dd);rows=[]
      while z.error_code=="0" and z.next():rows.append(z.get_row_data())
      assert z.error_code=="0" and len(rows)>=3000,(dd,z.error_code,z.error_msg,len(rows))
      t=pd.DataFrame(rows,columns=z.fields);assert set(fields)<=set(t) and t.date.eq(dd).all() and not t.code.duplicated().any()
      tmp=f.with_suffix(".tmp");t.to_csv(tmp,index=False);tmp.replace(f);time.sleep(1.5)
    t=pd.read_csv(f,dtype={"code":str,"tradestatus":str,"isST":str});assert set(fields)<=set(t) and len(t)>=3000 and t.date.eq(dd).all() and not t.code.duplicated().any()
    M.append(dict(date=dd,rows=len(t),bytes=f.stat().st_size,sha=hashlib.sha256(f.read_bytes()).hexdigest()))
    (o/"source_manifest_partial.json").write_text(json.dumps(M,indent=2))
    if len(M)%10==0:print("verified snapshots",len(M),len(D),"latest",dd,flush=True)
 finally:
  if logged:bs.logout()
 (o/"source_manifest.json").write_text(json.dumps(sorted(M,key=lambda x:x["date"]),indent=2));print("complete",len(M),flush=True)
if __name__=="__main__":main()
