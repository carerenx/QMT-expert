"""Independent older cross-asset public daily prices, 2017-09 onward.
Supplementary disjoint stress only; no broker."""
from pathlib import Path
import argparse,datetime,json,hashlib,urllib.request,urllib.parse,time,sys,socket
import pandas as pd,numpy as np
CODES=("511010","511260","518880","159934")
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 start="2017-09-01";end0="2020-06-30";manifest=[]
 for c in CODES:
    sym=("sz" if c.startswith("15") else "sh")+c;end=end0;rows={}
    for k in range(3):
        par={"_var":"kline_day","param":f"{sym},day,,{end},640,","r":"0.751892490072597"}
        url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+urllib.parse.urlencode(par);f=a.out/f"{c}_tx{k}.json"
        if not f.exists():
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"}),timeout=30) as u:f.write_bytes(u.read())
            time.sleep(.5)
        b=f.read_bytes();s=b.decode();q=json.loads(s[s.index("{"):].rstrip(";\r\n "))["data"][sym]["day"];assert q and q[-1][0]<=end
        for r in q:
            if r[0] in rows:assert rows[r[0]][:6]==r[:6]
            rows[r[0]]=r
        manifest.append(dict(code=c,url=url,file=f.name,rows=len(q),first=q[0][0],last=q[-1][0],sha256=hashlib.sha256(b).hexdigest()))
        if q[0][0]<start:break
        end=str(datetime.date.fromisoformat(q[0][0])-datetime.timedelta(days=1))
    z=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in [rows[d] for d in sorted(rows) if start<=d<=end0]],columns=["date","open","close","high","low","volume_lot","amount"])
    assert z.date.min()<=start and z.date.max()==end0
    z.to_csv(a.out/f"{c}_tx.csv",index=False);print(c,"Tencent",len(z),flush=True)
    (a.out/"tx_manifest.json").write_text(json.dumps(manifest,indent=2))
 sys.path.insert(0,str(a.root/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(40);import baostock as bs
 lg=bs.login();assert lg.error_code=="0";M=[]
 try:
    for c in CODES:
        sym=("sz." if c.startswith("15") else "sh.")+c;fields="date,code,open,high,low,close,volume,amount,adjustflag";f=a.out/f"{c}_bs.csv"
        q=bs.query_history_k_data_plus(sym,fields,start_date=start,end_date=end0,frequency="d",adjustflag="3");ll=[]
        while q.error_code=="0" and q.next():ll.append(q.get_row_data())
        assert q.error_code=="0" and ll;pd.DataFrame(ll,columns=q.fields).to_csv(f,index=False)
        M.append(dict(code=c,rows=len(ll),file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),source="BaoStock daily raw adjustflag 3",start=start,end=end0))
        print(c,"BaoStock",len(ll),flush=True);(a.out/"bs_manifest.json").write_text(json.dumps(M,indent=2));time.sleep(1.5)
 finally:bs.logout()
 audit=[]
 for c in CODES:
    tx=pd.read_csv(a.out/f"{c}_tx.csv");bs=pd.read_csv(a.out/f"{c}_bs.csv");z=tx.merge(bs[bs.volume>0],on="date",suffixes=("_tx","_bs"),validate="one_to_one")
    same={k:float((abs(z[k+"_tx"]-z[k+"_bs"])<=.0011).mean()) for k in ("open","high","low","close")}
    prior=json.loads((a.root/"dot_cross_asset_20270102"/f"{c}_daily.json").read_text())
    old=pd.DataFrame([[r[0],float(r[2])] for r in prior],columns=["date","close"]).merge(bs,on="date",suffixes=("_prior","_bs"))
    match=float((abs(old.close_prior-old.close_bs)<=.0011).mean())
    audit.append(dict(code=c,tx_days=len(tx),bs_days=len(bs),zero_volume=int((bs.volume==0).sum()),overlap=len(z),prior_overlap=len(old),prior_match=match,**same))
    assert min(same.values())>=.995 and match>=.995 and len(z)==len(tx)==len(bs[bs.volume>0])
 pd.DataFrame(audit).to_csv(a.out/"source_audit.csv",index=False);print(pd.DataFrame(audit).to_string(index=False))
if __name__=="__main__":main()

