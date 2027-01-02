"""Third public daily-source adjudication of remaining 34 fresh regular
stock-day conflicts. No threshold relaxation or assumed intraday reconstruction."""
import argparse,json,urllib.parse,urllib.request,hashlib,time,zipfile,io,sys
from pathlib import Path
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 root=a.root
 failures=pd.read_csv(root/"dot_v2_hybrid_minute_source_coverage_20270102"/"substitutions.csv",dtype={"code":str})
 failures=failures[(failures.gate=="regular")&failures.fresh&~failures.selected].copy()
 assert len(failures)==34
 A=np.load(root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:j for j,d in enumerate(D)};ci={c:k for k,c in enumerate(C)}
 vals={k:A[k] for k in ["open","high","low","close","preclose","volume","amount","trade","st"]}
 source=root/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv").set_index(["date","group"])
 zpath=root/"dot_12h_final_acceptance_20270102"/"raw_evidence"/"DotResearch_20270102_dynamic_281_stock_actual_windows.zip"
 z=zipfile.ZipFile(zpath);H=pd.read_csv(z.open("status_recovered_from_windows.csv")).set_index(["symbol","date"])
 sys.path.insert(0,str(root/"lib"));import pyarrow.parquet as pq
 manifests=[];tx={};raw={}
 for c,g in failures.groupby("code"):
    sym=("sh" if c.startswith("6") else "sz")+c
    end=g.day.max();q={"_var":"kline_day","param":f"{sym},day,,{end},640,","r":"0.751892490072597"}
    url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+urllib.parse.urlencode(q);file=a.out/(c+"_tx.json")
    try:
      if not file.exists():
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"}),timeout=25) as r:file.write_bytes(r.read())
        time.sleep(.5)
      b=file.read_bytes();t=b.decode();rows=json.loads(t[t.index("{"):].rstrip(";\r\n "))["data"][sym]["day"]
      q=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in rows],columns=["date","open","close","high","low","volume_lot","amount"]).set_index("date")
      tx[c]=q;manifests.append(dict(code=c,url=url,file=file.name,sha256=hashlib.sha256(b).hexdigest(),rows=len(q),first=q.index.min(),last=q.index.max(),requested=len(g)))
    except Exception as e:manifests.append(dict(code=c,url=url,error=str(e)))
    s=("sh." if c.startswith("6") else "sz.")+c
    raw[c]=pq.read_table(io.BytesIO(z.read("windows/"+s+".parquet"))).to_pandas()
 (a.out/"manifest.json").write_text(json.dumps(manifests,indent=2))
 result=[]
 for row in failures.itertuples():
    c=row.code;s=("sh." if c.startswith("6") else "sz.")+c;j=di[row.day];k=ci[s]
    official=np.array([vals[v][j,k] for v in ["open","high","low","close"]],float);vol=vals["volume"][j,k];amt=vals["amount"][j,k]
    f=M.loc[(row.event,row.group)];a0=np.load(source/"matrices"/f.file);i=a0["dates"].tolist().index(row.day);kk=a0["codes"].tolist().index(c);b=a0["bars"][i,:,kk,:]
    local=np.array([b[0,0],np.nanmax(b[:,1]),np.nanmin(b[:,2]),b[-1,3]])
    hf=raw[c][raw[c].date==row.day].sort_values("timestamp")
    hp=np.array([hf.open.iloc[0],hf.high.max(),hf.low.min(),hf.close.iloc[-1]]) if len(hf) else np.full(4,np.nan)
    t=tx.get(c);tt=t.loc[row.day] if t is not None and row.day in t.index else None
    price=np.array([tt.open,tt.high,tt.low,tt.close]) if tt is not None else np.full(4,np.nan)
    match=lambda a,b: bool(np.isfinite(a).all() and np.isfinite(b).all() and np.max(abs(a-b))<=.0051)
    result.append(dict(event=row.event,group=row.group,code=c,day=row.day,reason=row.reason,signal_day=row.signal_day,official_close=official[3],local_close=local[3],hf_close=hp[3],tx_close=price[3],tx_official=match(price,official),tx_local=match(price,local),tx_hf=match(price,hp),local_official=match(local,official),hf_official=match(hp,official),official_volume=vol,local_volume=float(np.nansum(b[:,4])),hf_volume=float(hf.volume.sum()) if len(hf) else np.nan,tx_volume=float(tt.volume_lot*100) if tt is not None else np.nan,official_amount=amt,local_amount=float(np.nansum(b[:,5])),hf_amount=float(hf.turnover.sum()) if len(hf) else np.nan,tx_amount=float(tt.amount) if tt is not None else np.nan))
 R=pd.DataFrame(result);R.to_csv(a.out/"adjudication.csv",index=False)
 print(R[["event","group","code","day","reason","tx_official","tx_local","tx_hf","local_official","hf_official"]].to_string(index=False));print(R[["tx_official","tx_local","tx_hf","local_official","hf_official"]].sum())
if __name__=="__main__":main()

