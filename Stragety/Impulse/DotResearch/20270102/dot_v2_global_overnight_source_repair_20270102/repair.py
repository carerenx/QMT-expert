
"""Study 447: frozen-calendar source repair and cash-dividend receipt accounting."""
from pathlib import Path
import argparse,json,hashlib,importlib.util,shutil
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def repair(r,o,cl,bars,q):
 src=r/"dot_ths_native_late_minute_20270102";c="510500";p=src/"raw"/(c+".json");M=json.loads((src/"source_manifest.json").read_text());entry=next(x for x in M if x["code"]==c);assert sha(p)==entry["sha256"]
 z=json.loads(p.read_bytes())["data"]["quote_data"][0]["value"];T=pd.DataFrame(z,columns=["time","open","high","low","close","volume","amount"]);T.time=pd.to_datetime(T.time,unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.tz_localize(None);T["date"]=T.time.dt.strftime("%Y-%m-%d");T["tick0"]=T.time.dt.hour*60+T.time.dt.minute
 raw=(r/"dot_etf_new_time_20270102"/(c+"_tx.json")).read_text(encoding="utf8");daily=pd.DataFrame([[x[0],*map(float,x[1:6]),float(x[8])*1e4] for x in json.loads(raw[raw.index("{"):].rstrip(";\r\n "))["data"]["sh"+c]["day"]],columns=["date","open","close","high","low","vol_lot","amount"]).set_index("date");daily["volume"]=daily.vol_lot*100
 D=cl.index.tolist();orig=bars[c].copy();origq=q[c].copy();rows=[]
 for j in range(D.index("2026-12-16"),D.index("2026-12-23")+1):
  dt=D[j];g=T[T.date==dt].copy();assert np.array_equal(g.tick0.to_numpy(),np.r_[570:691,781:901]);mx=g.tick0
  g["tick"]=np.where(mx<=690,np.maximum(575,570+((mx-570+4)//5)*5),780+((mx-780+4)//5)*5)
  v=g.groupby("tick").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("amount","sum"));assert np.array_equal(v.index.to_numpy(),np.r_[575:691:5,785:901:5]);x=v.to_numpy(float)
  d=daily.loc[dt];p0=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);err=float(abs(p0-d[["open","high","low","close"]].to_numpy(float)).max());ve=abs(x[:,4].sum()/d.volume-1);ae=abs(x[:,5].sum()/d.amount-1);barerr=np.any((x[:,4]>0)&((x[:,5]/np.maximum(x[:,4],1)<x[:,2]-.002)|(x[:,5]/np.maximum(x[:,4],1)>x[:,1]+.002)))
  ok=err<=.0011 and ve<=.01 and ae<=.01 and np.isfinite(x).all() and not barerr
  rows.append(dict(date=dt,old_strict=bool(q[c][j]),new_strict=bool(ok),ohlc_error=err,volume_rel=ve,amount_rel=ae,invalid_avg=bool(barerr),morning_close_max_diff=float(abs(orig[j,:6,3]-x[:6,3]).max())))
  if not q[c][j] and ok:bars[c][j]=x;q[c][j]=True
 # Never alter already strict data or the event signal and event calendar.
 assert np.array_equal(bars[c][origq],orig[origq])
 outside=np.ones(len(D),bool);outside[D.index("2026-12-16"):D.index("2026-12-23")+1]=False
 assert np.array_equal(bars[c][outside],orig[outside]) and np.array_equal(q[c][outside],origq[outside])
 A=pd.DataFrame(rows);A.to_csv(o/"source_repair.csv",index=False);print(A.to_string(index=False));np.savez_compressed(o/"repair_matrix.npz",dates=np.array(A.date),bars=bars[c][~outside],strict=q[c][~outside])
 (o/"source_proof.json").write_text(json.dumps(dict(ths_sha=sha(src/"raw"/(c+".json")),daily_sha=sha(r/"dot_etf_new_time_20270102"/(c+"_tx.json")),matrix_sha=sha(o/"repair_matrix.npz"),recovered=int((q[c]&~origq).sum()),changed_only_exit_window=True,unchanged_strict=True),indent=2))
def main():
 a=argparse.ArgumentParser();a.add_argument("--root",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();r=a.root;o=a.out;src=r/"dot_v2_global_overnight_shock_20270102"
 for f in ("frozen_events.csv","frozen_controls.csv","freeze_proof.json"):shutil.copyfile(src/f,o/f)
 # Load a locally versioned copy of frozen replay with only receipt accounting extension.
 m=module(o/"strategy.py");loader=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,audit=loader.load(r);repair(r,o,cl,bars,q)
 m.run(r,o,cl,bars,acts,q)
 v=pd.read_csv(o/"event_paths.csv");old=pd.read_csv(src/"event_paths.csv");keys=["date","kind","code","capital","stress","shock_date"]
 p=old.merge(v,on=keys,suffixes=("_old","_new"),validate="one_to_one");s=p[p.settled_old]
 assert len(p)==len(old)==len(v);assert s.settled_new.all() and (abs(s.ret_old-s.ret_new)<1e-10).all() and (abs(s.fees_old-s.fees_new)<1e-10).all()
 audit=p[~p.settled_old][keys+["settled_old","settled_new","ret_new","settlement_date","fees_new"]];audit.to_csv(o/"recovered_paths.csv",index=False);print(audit.to_string(index=False));(o/"comparison_proof.json").write_text(json.dumps(dict(old_settled_exact=len(s),newly_settled=int(audit.settled_new.sum()),still_unsettled=int((~audit.settled_new).sum()),frozen_events_sha=sha(o/"frozen_events.csv")),indent=2))
if __name__=="__main__":main()

