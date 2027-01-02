"""Retrieve actual defensive ETF minute coverage for 2026, preserving gaps."""
from pathlib import Path
import argparse,json,sys,socket,time,hashlib,numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True)
 sys.path.insert(0,str(r/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(65);import baostock as bs
 D=[q["date"] for q in json.loads((r/"dot_full_daily_actual_market_20270102"/"source_manifest.json").read_text()) if q["date"]>="2026-01-01"]
 # Fixed nonoverlapping windows across 2026, reuse probe cache only if entire day.
 probes=json.loads((o/"probe_manifest.json").read_text());codes=["sh.511010","sh.511260","sh.518880","sz.159934"];fields="date,time,code,open,high,low,close,volume,amount,adjustflag";M=[];lg=bs.login();assert lg.error_code=="0"
 try:
  for c in codes:
    frames=[];seen=set()
    for q in probes:
      if q["code"]!=c or not q["rows"]:continue
      f=raw/q["file"];assert hashlib.sha256(f.read_bytes()).hexdigest()==q["sha"];z=pd.read_csv(f,dtype={"time":str,"code":str});assert z.groupby("date").size().eq(48).all();frames.append(z);seen.update(z.date);M.append(q|{"source":"probe"})
    chunks=[];chunk=[]
    for d in D:
      if d in seen:
        if chunk:chunks.append(chunk);chunk=[]
      else:
        chunk.append(d)
        if len(chunk)==45:chunks.append(chunk);chunk=[]
    if chunk:chunks.append(chunk)
    for dates in chunks:
      start,end=dates[0],dates[-1];f=raw/f"{c}_{start}_{end}.csv"
      if f.exists():z=pd.read_csv(f,dtype={"time":str,"code":str})
      else:
        q=bs.query_history_k_data_plus(c,fields,start_date=start,end_date=end,frequency="5",adjustflag="3");rows=[]
        while q.error_code=="0" and q.next():rows.append(q.get_row_data())
        assert q.error_code=="0",(c,start,end,q.error_code,q.error_msg)
        z=pd.DataFrame(rows,columns=q.fields if q.fields else fields.split(","));z.to_csv(f,index=False);time.sleep(1.5)
      if len(z):
        assert set(z.date)<=set(dates) and z.groupby("date").size().eq(48).all() and not z.duplicated(["date","time"]).any();frames.append(z);seen.update(z.date)
      q=dict(code=c,start=start,end=end,rows=len(z),days=int(z.date.nunique()) if len(z) else 0,file=f.name,sha=hashlib.sha256(f.read_bytes()).hexdigest(),source="download")
      M.append(q);(o/"source_manifest_partial.json").write_text(json.dumps(M,indent=2));print(c,start,end,len(z),flush=True)
    T=pd.concat(frames).sort_values(["date","time"]);assert not T.duplicated(["date","time"]).any() and T.groupby("date").size().eq(48).all()
    T.to_csv(o/(c+"_local.csv"),index=False)
 finally:bs.logout()
 (o/"source_manifest.json").write_text(json.dumps(M,indent=2));print("done",len(M),flush=True)
if __name__=="__main__":main()
