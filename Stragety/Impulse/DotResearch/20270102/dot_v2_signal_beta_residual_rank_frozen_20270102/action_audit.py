"""Audit possible held stock corporate actions for frozen resilience targets.
Known proof is reused; unknown entitlements require documented issuer facts."""
from pathlib import Path
import argparse,sys,json
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 T=pd.read_csv(o/"actual_targets.csv");assert (o/"target_freeze.json").exists()
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:j for j,d in enumerate(D)};ci={c:k for k,c in enumerate(C)}
 close=A["close"];ref=A["preclose"];tr=A["trade"]
 proof=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 proof+=json.loads((r/"dot_v2_pulse_affordable_rank_selection_20270102"/"additional_issuer_proof.json").read_text())+json.loads((r/"dot_v2_novel_mid_jump_affordable_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_novel_large_jump_etf_validation_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_novel_dip_asset_validation_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));known={(x["code"],x["ex"]):x for x in proof}
 sys.path.insert(0,str(r/"lib"));import pyarrow.parquet as pq
 G=pq.read_table(r/"dot_tdx_gbbq_20270102"/"gbbq_latest.parquet").to_pandas();G=G[(G.category==1)&G.market.isin([0,1])].copy()
 G["date"]=pd.to_datetime(G.datetime.astype(str),format="%Y%m%d",errors="coerce").dt.strftime("%Y-%m-%d");G["symbol"]=np.where(G.market==1,"sh.","sz.")+G.code.astype(str).str.zfill(6)
 N=pd.read_csv(r/"v64/data/actions.csv",dtype={"code":str}).rename(columns={"cash":"native_cash","split":"native_split","payment":"native_payment"})
 rows=[]
 for ev in T.itertuples():
    j=di[ev.date]
    for sym in ev.picks.split():
        k=ci[sym]
        for i in range(j+1,min(j+(18 if ev.mode=="dip" else 9),len(D))):
            q=float(close[i-1,k]);v=float(ref[i,k])
            if np.isfinite(q) and np.isfinite(v) and abs(q-v)>.0051:
                rows.append(dict(event=ev.date,policy=ev.arm,group=ev.group,code=sym[3:],symbol=sym,date=D[i],prior_close=q,reference=v,gap=q-v,trade=int(tr[i,k]),known_proof=(sym[3:],D[i]) in known))
 Q=pd.DataFrame(rows);Q.to_csv(o/"potential_actions.csv",index=False)
 if len(Q):
    z=Q.groupby(["code","symbol","date","prior_close","reference","gap","trade","known_proof"]).size().rename("target_groups").reset_index()
    z=z.merge(G[["symbol","date","hongli_panqianliutong","songgu_qianzongguben","peigujia_qianzongguben","peigu_houzongguben"]],on=["symbol","date"],how="left").merge(N[["code","date","native_cash","native_split","native_payment"]],on=["code","date"],how="left")
    z.to_csv(o/"unique_actions.csv",index=False);print(z[~z.known_proof].to_string(index=False))
    print("unique",len(z),"unknown",int((~z.known_proof).sum()))
if __name__=="__main__":main()





