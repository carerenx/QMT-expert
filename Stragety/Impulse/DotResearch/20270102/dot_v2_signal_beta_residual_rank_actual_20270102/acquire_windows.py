"""Actual holding windows for frozen residual rank arms, exact shared stock source reuse."""
from pathlib import Path
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def mod(p,n):s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;H=json.loads((o/"target_freeze.json").read_text());assert sha(o/"actual_targets.csv")==H["sha"] and sha(o/"signal_audit.csv")==H["signal_sha"];T=pd.read_csv(o/"actual_targets.csv",dtype={"trigger":str});E=pd.read_csv(o/"event_freeze.csv",dtype={"trigger":str});T=T.merge(E[["date","folder","hold","cohort"]],on="date",validate="many_to_one");Q=pd.read_csv(o/"signal_audit.csv",dtype={"symbol":str}).set_index(["date","symbol"])
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={c:k for k,c in enumerate(C)};a0={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py","source");reader=m.Sources(r,o,a0,D,C);extras={};pub={}
 folders=set(E.folder)|{"dot_v2_residual_dip_extra_hf_20270102","dot_v2_residual_dip_extra_hf_stage2_20270102","dot_v2_pulse_affordable_rank_selection_20270102"}
 for name in folders:
  d=r/name
  mf=d/"public_manifest.json"
  if mf.exists():
   for x in json.loads(mf.read_text()):pub.setdefault(x["symbol"],[]).append((d/"raw_public"/x["file"],x))
  for path in (d,d/"extra_hf",d/"holding_hf"):
   mf=path/"manifest.json"
   if mf.exists():
    for x in json.loads(mf.read_text()):
     if "raw_sha" in x:extras[x["symbol"]]=(path/(x["symbol"]+".parquet"),x)
 for path in (o/"extra_hf",o/"holding_hf"):
  mf=path/"manifest.json"
  if mf.exists():
   for x in json.loads(mf.read_text()):
    if "raw_sha" in x:extras[x["symbol"]]=(path/(x["symbol"]+".parquet"),x)
 cache={};pcache={};found={};M=[];cov=[];mat=o/"matrices";mat.mkdir(exist_ok=True)
 def get(sym,d):
  key=(sym,d)
  if key in found:return found[key]
  b,rg,ss,source=reader.get(sym,d,allow_public=False)
  if not ss and source!="official_nontrade" and sym in extras:
   f,x=extras[sym];assert sha(f)==x["raw_sha"]
   if sym not in cache:
    q=reader.pq.read_table(f).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d");cache[sym]={d0:w for d0,w in q.groupby("date")}
   v=reader.day_aggregate(cache[sym].get(d));rr,st,_=reader.validate(sym,d,v)
   if rr and (st or not rg):b,rg,ss,source=v,rr,st,"pinned_hf"
  if not ss and source!="official_nontrade":
   for f,x in pub.get(sym,[]):
    if not x["start"]<=d<=x["end"]:continue
    if f not in pcache:
     assert sha(f)==x["sha256"];z=pd.read_csv(f,dtype={"time":str,"code":str});pcache[f]={d0:w for d0,w in z.groupby("date")}
    v=reader.day_aggregate(pcache[f].get(d));rr,st,_=reader.validate(sym,d,v)
    if rr and (st or not rg):b,rg,ss,source=v,rr,st,"verified_public_cache"
    if ss:break
  found[key]=(b,rg,ss,source);return found[key]
 try:
  for date,W in T.groupby("date",sort=True):
   e=W.iloc[0];src=r/e.folder;f0=pd.read_csv(src/"matrix_manifest.csv");f0=f0[(f0.date==date)&(f0.arm=="baseline")].iloc[0];f=src/"matrices"/f0.file;assert sha(f)==f0.sha and f0.clean
   with np.load(f) as z:original={k:z[k].copy() for k in z.files}
   ds=original["dates"].tolist();bc=original["codes"].tolist();j=di[date];assert len(ds)==e.hold+6;new=sorted(set(" ".join(W.picks).split())-set(("sh." if c.startswith("6") else "sz.")+c for c in bc[1:]))
   for sym in new:
    k=ci[sym];missing=[day for t,day in enumerate(ds) if t and a0["trade"][j+t,k]==1 and not get(sym,day)[1]]
    if missing:
     reader.public_window(sym,missing[0],missing[-1])
     for day in missing:
      b=reader.day_aggregate(reader.public_day(sym,day));rg,ss,why=reader.validate(sym,day,b);found[(sym,day)]=(b if rg else None,rg,ss,"public_baostock5m" if rg else "public_"+why)
   for t in W.itertuples():
    names=t.picks.split();codes=[bc[0]]+[x[3:] for x in names];n=len(ds);v={k:np.empty_like(x) for k,x in original.items() if k not in ("codes","dates")};v["dates"]=np.asarray(ds);v["codes"]=np.asarray(codes)
    for key in ("bars","price","reference","active","st","observed","quality","strict"):
     if key=="bars":v[key][:,:,0,:]=original[key][:,:,0,:]
     else:v[key][:,0]=original[key][:,0]
    for k,sym in enumerate(names,1):
     code=sym[3:]
     if code in bc:
      x=bc.index(code)
      for key in ("bars","price","reference","active","st","observed","quality","strict"):
       if key=="bars":v[key][:,:,k,:]=original[key][:,:,x,:]
       else:v[key][:,k]=original[key][:,x]
      # Selected baseline rank quote must be unchanged.
      f1=o/"signal_bars"/f"{sym}_{date}.npy";assert sha(f1)==Q.loc[(date,sym),"sha"];sig=np.load(f1)
      assert np.allclose(sig[:6],v["bars"][0,:6,k,:],atol=1e-5,rtol=1e-6),(date,sym,"shared signal conflict")
      for i,day in enumerate(ds):cov.append(dict(event=date,arm=t.arm,code=sym,day=day,active=bool(v["active"][i,k]),regular=bool(v["quality"][i,k]),strict=bool(v["strict"][i,k]),source="exact_shared_baseline"))
      continue
     ix=ci[sym];v["bars"][:,:,k,:]=np.nan;v["observed"][:,k]=False;v["quality"][:,k]=False;v["strict"][:,k]=False
     for i,day in enumerate(ds):
      a1=j+i;v["price"][i,k]=a0["close"][a1,ix];v["reference"][i,k]=a0["preclose"][a1,ix];v["active"][i,k]=a0["trade"][a1,ix]==1;v["st"][i,k]=a0["st"][a1,ix]==1
      if not v["active"][i,k]:continue
      if i==0:
       f1=o/"signal_bars"/f"{sym}_{date}.npy";assert sha(f1)==Q.loc[(date,sym),"sha"];b=np.load(f1);rg,ss,_=reader.validate(sym,date,b);assert rg;source="frozen_new_signal"
      else:b,rg,ss,source=get(sym,day)
      if b is not None:v["bars"][i,:,k,:]=b;v["observed"][i,k]=True
      v["quality"][i,k]=rg;v["strict"][i,k]=ss;cov.append(dict(event=date,arm=t.arm,code=sym,day=day,active=True,regular=rg,strict=ss,source=source))
    clean=bool((v["quality"][:,1:]|~v["active"][:,1:]).all() and v["quality"][0,0]);strict=bool((v["strict"][:,1:]|~v["active"][:,1:]).all() and v["strict"][0,0]);file=mat/f"{date}_{t.arm}.npz";np.savez_compressed(file,**v)
    M.append(dict(date=date,arm=t.arm,file=file.name,sha=sha(file),clean=clean,strict_clean=strict,baseline_sha=f0.sha,changed=t.changed))
   pd.DataFrame(M).to_csv(o/"matrix_manifest.csv",index=False);pd.DataFrame(cov).to_csv(o/"daily_coverage.csv",index=False);print("event",date,"matrices",len(M),"regular",sum(x["clean"] for x in M),flush=True)
 finally:reader.close()
 print(pd.DataFrame(M).groupby(["arm","clean","strict_clean"]).size().to_string())
if __name__=="__main__":main()

