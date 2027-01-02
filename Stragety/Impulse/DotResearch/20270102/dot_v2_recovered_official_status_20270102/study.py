"""Study379: complementary independently verified actual minute sources.
Never interpolate, never use future outcomes to choose stock targets.
Choose local first, then exact audited HF 1m aggregated to 5m for whole
stock-day (no splice inside a bar/day). Record every substitution."""
from pathlib import Path
import argparse,json,hashlib,zipfile,io,sys
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
def sha(x):return hashlib.sha256(x).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 root=a.root;out=a.out;out.mkdir(exist_ok=True,parents=True)
 for gate in ("regular","strict"):(out/gate).mkdir(exist_ok=True)
 sys.path.insert(0,str(root/"lib"));import pyarrow.parquet as pq
 zpath=root/"dot_12h_final_acceptance_20270102"/"raw_evidence"/"DotResearch_20270102_dynamic_281_stock_actual_windows.zip"
 assert sha(zpath.read_bytes())=="611c15fa030a260cc1d95da2f7df92edd86159140357c745ca1edf07ab3767ab"
 z=zipfile.ZipFile(zpath)
 hd=pd.read_csv(z.open("hf_daily_audit.csv"));status=pd.read_csv(z.open("status_recovered_from_windows.csv"));sig=pd.read_csv(z.open("hf_signal_crosscheck.csv"))
 assert not hd.duplicated(["symbol","date"]).any() and not status.duplicated(["symbol","date"]).any() and not sig.duplicated(["symbol","date","group"]).any()
 H=hd.set_index(["symbol","date"]);S=status.set_index(["symbol","date"]);Q=sig.set_index(["symbol","date","group"])
 source=root/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv")
 A=np.load(root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:j for j,d in enumerate(D)};ci={c:k for k,c in enumerate(C)}
 vals={k:A[k] for k in ["open","high","low","close","preclose","volume","amount","trade","st"]}
 cert=pd.read_csv(out/"status_certification.csv",dtype={"code":str}).set_index(["event","group","symbol","day"]);assert cert.certified.all()
 cache={};provenance=[];groups=[];manifest=[]
 def alternate(symbol,day,group,signal,event):
    key=(symbol,day)
    if key not in H.index or key not in S.index:return None,"hf_not_available"
    h=H.loc[key];s=S.loc[key]
    c0=cert.loc[(event,group,symbol,day)] if (event,group,symbol,day) in cert.index else None
    if not(bool(h.quality) and bool(h.reference_verified) and ((bool(s.status_known) and bool(s.raw_match) and bool(s.ref_match)) or c0 is not None)):return None,"hf_not_exact"
    j=di[day];k=ci[symbol]
    if vals["trade"][j,k]!=1:return None,"status_disagreement"
    if c0 is None and (not bool(s.bs_active) or bool(s.bs_st)!=bool(vals["st"][j,k])):return None,"status_disagreement"
    if c0 is not None and (int(c0.official_st)!=int(vals["st"][j,k]) or abs(c0.official_reference-vals["preclose"][j,k])>.0051):return None,"status_disagreement"
    if signal:
        if c0 is not None:
            u=pd.Series(dict(price_frozen=c0.frozen_price,vol_frozen=c0.frozen_volume,signal_quality=True,prior_reference_match=True,price_match=True,volume_rel=0.))
        else:
            sk=(symbol,day,group)
            if sk not in Q.index:return None,"hf_signal_missing"
            u=Q.loc[sk]
        if not (bool(u.signal_quality) and bool(u.prior_reference_match) and bool(u.price_match) and u.volume_rel<=.01):return None,"hf_signal_mismatch"
    if symbol not in cache:
        name="windows/"+symbol+".parquet"
        raw=z.read(name);q=pq.read_table(io.BytesIO(raw)).to_pandas()
        cache[symbol]={d:w for d,w in q.groupby("date")}
    if day not in cache[symbol]:return None,"hf_day_missing"
    w=cache[symbol][day].sort_values("timestamp")
    if len(w)!=241 or w.timestamp.duplicated().any():return None,"hf_bad_minute_grid"
    minute=w.timestamp.dt.hour*60+w.timestamp.dt.minute
    if not np.array_equal(minute.to_numpy(),np.r_[570:691,781:901]):return None,"hf_bad_clock"
    w=w.copy();w["tick"]=np.where(minute<=690,np.maximum(575,570+((minute-570+4)//5)*5),780+((minute-780+4)//5)*5)
    g=w.groupby("tick").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("turnover","sum"))
    if not np.array_equal(g.index.to_numpy(),GRID):return None,"hf_bad_5m_grid"
    b=g.to_numpy(float);official=[vals[x][j,k] for x in ["open","high","low","close"]]
    now=[b[0,0],b[:,1].max(),b[:,2].min(),b[-1,3]]
    if max(abs(np.array(now)-official))>.0051:return None,"hf_official_daily_price_conflict"
    if abs(b[:,4].sum()/max(vals["volume"][j,k],1)-1)>.01 or abs(b[:,5].sum()/max(vals["amount"][j,k],1)-1)>.01:return None,"hf_official_daily_size_conflict"
    vwap=np.divide(b[:,5],b[:,4],out=np.full(48,np.nan),where=b[:,4]>0)
    if (~np.isfinite(b).all(1)|(b[:,4]<0)|(b[:,1]<b[:,2])|((b[:,4]>0)&((vwap<b[:,2]-.011)|(vwap>b[:,1]+.011)))).any():return None,"hf_invalid_bar"
    if signal:
       if abs(b[5,3]-u.price_frozen)>.0051 or abs(b[5,4]/max(u.vol_frozen,1)-1)>.01:return None,"hf_aggregated_signal_mismatch"
    return b.astype(np.float32),"hf_exact"
 for ev in M.itertuples():
    path=source/"matrices"/ev.file;assert sha(path.read_bytes())==ev.sha
    with np.load(path) as fi:x={k:fi[k].copy() for k in fi.files}
    for gate in ("regular","strict"):
      y={k:v.copy() for k,v in x.items()}
      flag=(y["quality"] if gate=="regular" else y["strict"]).copy()
      y["quality"]=flag.copy();selected=0;fail=0
      for i,day in enumerate(y["dates"]):
       for k,code in enumerate(y["codes"][1:],1):
        if not y["active"][i,k] or flag[i,k]:continue
        sym=("sh." if code.startswith("6") else "sz.")+code
        b,reason=alternate(sym,day,ev.group,i==0,ev.date)
        if b is not None:
            y["bars"][i,:,k,:]=b;y["observed"][i,k]=True;y["quality"][i,k]=True;y["strict"][i,k]=True;selected+=1
        else:fail+=1
        provenance.append(dict(event=ev.date,group=ev.group,gate=gate,code=code,day=day,selected=b is not None,reason=reason,signal_day=i==0,fresh=ev.fresh))
      old_clean=bool((flag[:,1:]|~y["active"][:,1:]).all() and flag[:,0].all())
      clean=bool((y["quality"][:,1:]|~y["active"][:,1:]).all() and y["quality"][:,0].all())
      groups.append(dict(date=ev.date,group=ev.group,gate=gate,fresh=ev.fresh,old_clean=old_clean,combined_clean=clean,recovered=clean and not old_clean,substitutions=selected,remaining_failed=fail))
      if clean and not old_clean:
        f=out/gate/ev.file;np.savez_compressed(f,**y);manifest.append(dict(date=ev.date,group=ev.group,gate=gate,file=str(f.relative_to(out)),sha256=sha(f.read_bytes()),substitutions=selected,fresh=ev.fresh))
 G=pd.DataFrame(groups);P=pd.DataFrame(provenance);G.to_csv(out/"group_coverage.csv",index=False);P.to_csv(out/"substitutions.csv",index=False);pd.DataFrame(manifest).to_csv(out/"recovered_manifest.csv",index=False)
 print(G.groupby(["gate","fresh"])[["old_clean","combined_clean","recovered","substitutions","remaining_failed"]].sum().to_string());print(P.groupby(["gate","reason"]).size().to_string())
 (out/"result.json").write_text(json.dumps(dict(groups=len(M),recovered=len(manifest),source_sha=sha(zpath.read_bytes()),provenance_rows=len(P)),indent=2))
if __name__=="__main__":main()



