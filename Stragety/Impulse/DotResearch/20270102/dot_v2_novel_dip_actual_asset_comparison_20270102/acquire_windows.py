"""After actual quote target freeze, assemble local verified real holding matrices."""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--freeze-resolved",action="store_true");a=p.parse_args();r=a.root;o=a.out
 h=o/"target_freeze.json";f=o/"actual_targets.csv"
 if a.freeze_resolved and not f.exists():
    t=pd.read_csv(o/"resolved_targets_partial.csv");t=t.sort_values(["date","arm"]);assert len(t)>0
    t.to_csv(f,index=False);H=dict(sha=sha(f),rank_sha=sha(o/"rank_freeze.csv"),quote_sha=sha(o/"quote_audit.csv"),blocked_sha=sha(o/"blocked_groups.csv"),pairs=t.date.nunique(),arms=len(t));h.write_text(json.dumps(H,indent=2))
 H=json.loads(h.read_text());assert sha(f)==H["sha"] and sha(o/"quote_audit.csv")==H["quote_sha"];T=pd.read_csv(f)
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={c:i for i,c in enumerate(C)};a0={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 base=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","etf");cl,adj,bars,act,quality,audit=base.load(r);assert D==cl.index.tolist()
 refs={};prices={}
 for code in ("510300","510500"):
  ac=act[code];price=cl[code].to_numpy();div=np.array([ac.get(d,(0.,1.,""))[0] for d in D]);split=np.array([ac.get(d,(0.,1.,""))[1] for d in D]);refs[code]=(np.r_[price[0],price[:-1]]-div)/split;prices[code]=price
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py","verify");reader=m.Sources(r,o,a0,D,C)
 extras={}
 for path in [r/"dot_v2_residual_dip_extra_hf_20270102",r/"dot_v2_residual_dip_extra_hf_stage2_20270102",r/"dot_v2_pulse_affordable_rank_selection_20270102"/"extra_hf",r/"dot_v2_novel_mid_jump_affordable_20270102"/"extra_hf",r/"dot_v2_novel_large_jump_etf_validation_20270102"/"extra_hf",r/"dot_v2_recent_cross_jump_coverage_20270102"/"extra_hf",o/"extra_hf",o/"holding_hf"]:
  mf=path/"manifest.json"
  if mf.exists():
   for x in json.loads(mf.read_text()):
    if "raw_sha" in x:extras[x["symbol"]]=(path,x)
 cache={};found={};manifest=[];cov=[];out=o/"matrices";out.mkdir(exist_ok=True)
 def get(sym,d):
  key=(sym,d)
  if key in found:return found[key]
  b,reg,strict,source=reader.get(sym,d,allow_public=False)
  if not strict and source!="official_nontrade" and sym in extras:
   path,x=extras[sym]
   if sym not in cache:
    f=path/(sym+".parquet");assert sha(f)==x["raw_sha"];q=reader.pq.read_table(f).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d");cache[sym]={a:t for a,t in q.groupby("date")}
   candidate=reader.day_aggregate(cache[sym].get(d));rg0,ss0,_=reader.validate(sym,d,candidate)
   if rg0 and (ss0 or not reg):b,reg,strict,source=candidate,rg0,ss0,"extra_hf"
  # Public fallback requested in a single bounded missing holding window per symbol/event.
  found[key]=(b,reg,strict,source);return found[key]
 Q=pd.read_csv(o/"quote_audit.csv",dtype={"symbol":str});Q=Q[Q.eligible].set_index(["date","symbol"])
 for e in T.itertuples():
  j=di[e.date];ds=D[j:j+18];n=len(ds);names=e.picks.split();trigger="510300" if e.group=="hs300" else "510500";price=prices[trigger];ref=refs[trigger];codes=[trigger]+[c[3:] for c in names]
  b=np.full((n,48,6,6),np.nan,np.float32);cl0=np.full((n,6),np.nan,np.float32);ref0=cl0.copy();active=np.zeros((n,6),bool);st=active.copy();obs=active.copy();reg=active.copy();strict=active.copy()
  b[:,:,0,:]=bars[trigger][j:j+n];cl0[:,0]=price[j:j+n];ref0[:,0]=ref[j:j+n];active[:,0]=True;obs[:,0]=quality[trigger][j:j+n];reg[:,0]=obs[:,0];strict[:,0]=obs[:,0]
  assert reg[0,0]
  for k,sym in enumerate(names,1):
   ix=ci[sym]
   missing=[day for t,day in enumerate(ds) if t>0 and a0["trade"][j+t,ix]==1 and not get(sym,day)[1]]
   if missing:
    reader.public_window(sym,missing[0],missing[-1])
    for day in missing:
     v0=reader.day_aggregate(reader.public_day(sym,day));rg0,ss0,why=reader.validate(sym,day,v0);found[(sym,day)]=(v0 if rg0 else None,rg0,ss0,"public_baostock5m" if rg0 else "public_"+why)
   for t,d in enumerate(ds):
    a1=j+t;cl0[t,k]=a0["close"][a1,ix];ref0[t,k]=a0["preclose"][a1,ix];active[t,k]=a0["trade"][a1,ix]==1;st[t,k]=a0["st"][a1,ix]==1
    if not active[t,k]:continue
    if t==0:
      fx=o/"signal_bars"/f"{sym}_{d}.npy";assert sha(fx)==Q.loc[(e.date,sym),"bar_sha"];v=np.load(fx);rg,ss,_=reader.validate(sym,d,v);assert rg;src="frozen_signal"
    else:v,rg,ss,src=get(sym,d)
    if v is not None:b[t,:,k,:]=v;obs[t,k]=True
    reg[t,k]=rg;strict[t,k]=ss
    cov.append(dict(event=e.date,arm=e.arm,code=sym,day=d,active=True,regular=rg,strict=ss,source=src))
  clean=bool(reg[0,0] and (reg[:,1:]|~active[:,1:]).all());sclean=bool(strict[0,0] and (strict[:,1:]|~active[:,1:]).all())
  f=out/f"{e.date}_{e.arm}.npz";np.savez_compressed(f,dates=np.array(ds),codes=np.array(codes),bars=b,price=cl0,reference=ref0,active=active,st=st,observed=obs,quality=reg,strict=strict)
  manifest.append(dict(date=e.date,arm=e.arm,clean=clean,strict_clean=sclean,file=f.name,sha=sha(f)))
 pd.DataFrame(cov).to_csv(o/"daily_coverage.csv",index=False);pd.DataFrame(manifest).to_csv(o/"matrix_manifest.csv",index=False);reader.close();print(pd.DataFrame(manifest).groupby(["arm","clean","strict_clean"]).size().to_string())
if __name__=="__main__":main()





