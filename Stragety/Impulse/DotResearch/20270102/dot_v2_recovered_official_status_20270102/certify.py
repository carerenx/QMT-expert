"""Restore missing historical status provenance from hash-verified raw
official daily rows; does not assume any recovered minute data yet."""
from pathlib import Path
import argparse,json,hashlib,zipfile
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();root=a.root;out=a.out;out.mkdir(exist_ok=True,parents=True)
 prior=pd.read_csv(root/"dot_v2_hybrid_remaining_daily_adjudication_20270102"/"adjudication.csv",dtype={"code":str});target=prior[prior.reason=="hf_not_exact"].copy();assert len(target)==29
 zpath=root/"dot_12h_final_acceptance_20270102/raw_evidence/DotResearch_20270102_dynamic_281_stock_actual_windows.zip"
 z=zipfile.ZipFile(zpath);h=pd.read_csv(z.open("hf_daily_audit.csv")).set_index(["symbol","date"]);s=pd.read_csv(z.open("status_recovered_from_windows.csv")).set_index(["symbol","date"])
 man={x["date"]:x for x in json.loads((root/"dot_full_daily_actual_market_20270102/source_manifest.json").read_text())}
 selected=pd.read_csv(root/"dot_historical_constituent_target_freeze_20270102/observed_rank.csv",dtype={"code":str});rank=pd.read_csv(root/"dot_historical_constituent_target_freeze_20270102/ranks_before_quote.csv",dtype={"code":str})
 records=[]
 for x in target.itertuples():
    sym=("sh." if x.code.startswith("6") else "sz.")+x.code;day=x.day
    v=man[day];path=root/v["path"];raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==v["sha256"]
    Q=pd.read_csv(path,dtype={"code":str,"tradestatus":str,"isST":str});assert len(Q)==v["rows"];r=Q[Q.code==sym];assert len(r)==1;r=r.iloc[0]
    h0=h.loc[(sym,day)];s0=s.loc[(sym,day)];assert bool(h0.quality) and bool(h0.reference_verified)
    source_reference=float(s0.reference);official_reference=float(r.preclose)
    certified=bool(str(r.tradestatus)=="1" and str(r.isST) in ("0","1") and float(r.volume)>0 and abs(source_reference-official_reference)<=.0051 and x.tx_official and x.tx_hf and abs(float(x.hf_volume)/float(r.volume)-1)<=.01 and abs(float(x.hf_amount)/float(r.amount)-1)<=.01)
    frozen_price=frozen_vol=np.nan
    if x.signal_day:
       q=selected[(selected.date==x.event)&(selected.group==x.group)&(selected.code==x.code)];rr=rank[(rank.date==x.event)&(rank.group==x.group)&(rank.code==x.code)]
       assert len(q)==len(rr)==1
       certified=certified and bool(q.iloc[0].valid) and abs(float(rr.iloc[0].ref)-official_reference)<=.0051 and str(r.isST)=="0"
       frozen_price=float(q.iloc[0].actual5m_price);frozen_vol=float(q.iloc[0].volume)
    records.append(dict(event=x.event,group=x.group,code=x.code,symbol=sym,day=day,certified=certified,official_trade=int(r.tradestatus),official_st=int(r.isST),official_reference=official_reference,source_reference=source_reference,signal_day=x.signal_day,frozen_price=frozen_price,frozen_volume=frozen_vol,source_path=v["path"],sha256=v["sha256"]))
 R=pd.DataFrame(records);R.to_csv(out/"status_certification.csv",index=False);print(R[["event","group","code","day","certified","official_st","official_reference","source_reference"]].to_string(index=False));print("certified",int(R.certified.sum()),"of",len(R))
if __name__=="__main__":main()

