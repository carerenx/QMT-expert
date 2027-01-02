"""Exchange closure convention compatibility, independent of strategy returns.
SSE funds transitioned from continuous close to closing auction on 2026-07-06.
Before that, independently known official closing price is VWAP of last minute,
not necessarily last trade. Recover only actual observed raw 5m data where
the official close lies in the last traded 5m range, official open agrees,
and full-day volume/amount match to 1bp. No substitute price or strict upgrade.
"""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import numpy as np,pandas as pd
URLS=["https://www.sse.com.cn/lawandrules/sselawsrules2025/repeal/rules/c/c_20250612_10824490.shtml","https://big5.sse.com.cn/site/cht/www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20260424_10816474.shtml","https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/exchange/c/c_20260424_10816482.shtml"]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 s=importlib.util.spec_from_file_location("audit",o/"audit.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 original=o/"defensive_actual_matrices.npz";proof=json.loads((o/"proof.json").read_text());assert hashlib.sha256(original.read_bytes()).hexdigest()==proof["matrix_sha"]
 z=np.load(original);D=z["dates"].tolist();C=z["codes"].tolist();A=z["bars"].copy();regular=z["regular"].copy();strict=z["strict"].copy();old=A.copy();old_reg=regular.copy();old_strict=strict.copy();M=json.loads((o/"source_manifest.json").read_text());rows=[]
 for k,c in enumerate(C):
    if c not in ("511010","511260","518880"):continue
    parts=[]
    for x in M:
      if x["code"]!="sh."+c or not x["rows"]:continue
      f=o/"raw"/x["file"];assert hashlib.sha256(f.read_bytes()).hexdigest()==x["sha"];parts.append(pd.read_csv(f,dtype={"code":str,"time":str}))
    b=pd.concat(parts).sort_values(["date","time"]);assert not b.duplicated(["date","time"]).any()
    g={d:t for d,t in b.groupby("date")};v=m.daily(r,c)
    for i,dt in enumerate(D):
      if old_reg[i,k]:continue
      assert dt<"2026-07-06",("unexpected post change discrepancy",c,dt)
      t=g[dt];grid=t.time.str[8:10].astype(int)*60+t.time.str[10:12].astype(int);assert np.array_equal(grid.to_numpy(),m.GRID);x=t[m.COL].to_numpy(float);d=v.loc[dt]
      assert np.isfinite(x).all() and (x[:,:4]>0).all() and (x[:,4:]>=0).all() and (x[:,1]+1e-8>=np.maximum(x[:,0],x[:,3])).all() and (x[:,2]-1e-8<=np.minimum(x[:,0],x[:,3])).all()
      ve=abs(x[:,4].sum()/d.volume-1);ae=abs(x[:,5].sum()/d.amount-1)
      ok=abs(x[0,0]-d.open)<=.0011 and x[-1,2]-.0011<=d.close<=x[-1,1]+.0011 and ve<=.0001 and ae<=.0001
      if ok:A[i,k]=x;regular[i,k]=True
      rows.append(dict(code=c,date=dt,accepted=bool(ok),official_close=d.close,last_trade=x[-1,3],final_low=x[-1,2],final_high=x[-1,1],open_diff=abs(x[0,0]-d.open),volume_rel=ve,amount_rel=ae,reason="pre_SSE_closing_convention_compatible" if ok else "unverified"))
 assert np.array_equal(A[old_reg],old[old_reg]) and np.array_equal(strict,old_strict)
 pd.DataFrame(rows).to_csv(o/"closing_convention_recovery.csv",index=False);out=o/"defensive_convention_matrices.npz";np.savez_compressed(out,dates=np.array(D),codes=np.array(C),bars=A,regular=regular,strict=strict)
 result=dict(original_matrix_sha=proof["matrix_sha"],matrix_sha=hashlib.sha256(out.read_bytes()).hexdigest(),rule_sources=URLS,recovered=int((regular&~old_reg).sum()),original_regular=int(old_reg.sum()),regular=int(regular.sum()),all_four_regular=int(regular.all(1).sum()),all_four_strict=int(strict.all(1).sum()),old_values_identical=True,strict_unchanged=True,rule_change="2026-07-06",official_close_not_reconstructed=True)
 (o/"closing_convention_proof.json").write_text(json.dumps(result,indent=2));print(result)
if __name__=="__main__":main()
