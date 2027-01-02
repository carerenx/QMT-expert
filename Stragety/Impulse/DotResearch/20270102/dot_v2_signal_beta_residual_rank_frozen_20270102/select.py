"""New 10am beta-residual stock selection. Exploratory on fixed 40 novel dates."""
from pathlib import Path
import argparse,hashlib,json,math,importlib.util
import numpy as np,pandas as pd
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--allow-public",action="store_true");a=p.parse_args();r=a.root;o=a.out
 if (o/"target_freeze.json").exists():print("immutable targets");return
 folders=["dot_v2_novel_mid_jump_affordable_20270102","dot_v2_novel_large_jump_etf_validation_20270102","dot_v2_recent_cross_jump_coverage_20270102","dot_v2_novel_dip_asset_validation_20270102"];events=[];ranks=[];base=[];sources={};extra={};public={}
 for name in folders:
  d=r/name;H=json.loads((d/"freeze.json").read_text());assert sha(d/"event_freeze.csv")==H["event_sha"] and sha(d/"rank_freeze.csv")==H["rank_sha"]
  t=pd.read_csv(d/"event_freeze.csv",dtype={"trigger":str});t["folder"]=name;events.append(t)
  z=pd.read_csv(d/"rank_freeze.csv",dtype={"code":str});ranks.append(z[z["rank"]<=8]);b=pd.read_csv(d/"actual_targets.csv");base.append(b[b.arm=="baseline"])
  mf=d/"public_manifest.json"
  if mf.exists():
   for v in json.loads(mf.read_text()):
    public.setdefault(v["symbol"],[]).append((d/"raw_public"/v["file"],v))
  for sub in ("extra_hf","holding_hf"):
   mf=d/sub/"manifest.json"
   if mf.exists():
    for v in json.loads(mf.read_text()):
     if "raw_sha" in v:extra[v["symbol"]]=(d/sub/(v["symbol"]+".parquet"),v)
 E=pd.concat(events,ignore_index=True);B=pd.concat(base,ignore_index=True);T=pd.concat(ranks,ignore_index=True);assert E.date.nunique()==40 and len(T)==320 and B.date.nunique()==40
 E.to_csv(o/"event_freeze.csv",index=False);T.to_csv(o/"candidate_prefix.csv",index=False);B.to_csv(o/"baseline_targets.csv",index=False)
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={s:i for i,s in enumerate(C)};actual={k:A[k] for k in ("open","high","low","close","preclose","volume","amount","trade","st")}
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","etf");cl,adj,bars,act,q,audit=L.load(r);assert cl.index.tolist()==D
 older_src=r/"dot_v2_older_independent_source_20270102";Q=mod(older_src/"daily_proxy.py","older");d0,older,ac0,aa=Q.prepare(r,older_src)
 warm=r/"dot_v2_market_synchrony_warmup_source_20270102";pre=sorted(json.loads((warm/"build_source_manifest.json").read_text()),key=lambda x:x["date"])[-60:];hist=[]
 for z in pre:
  f=warm/"raw"/(z["date"]+".csv");assert sha(f)==z["sha"];hist.append(pd.read_csv(f,dtype={"code":str}).set_index("code").reindex(C))
 def arr(k,col):return np.concatenate([np.asarray([pd.to_numeric(x[col],errors="coerce").to_numpy(float) for x in hist]),k],axis=0)
 close,ref,trade,st=arr(actual["close"],"close"),arr(actual["preclose"],"preclose"),arr(actual["trade"],"tradestatus"),arr(actual["st"],"isST");allD=[z["date"] for z in pre]+D
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py","reader");reader=m.Sources(r,o,actual,D,C);cache={};sig=o/"signal_bars";sig.mkdir(exist_ok=True);rows=[];targets=[];blocked=[]
 def quote(sym,d,folder):
  v=None;src="";f=r/folder/"signal_bars"/f"{sym}_{d}.npy"
  if f.exists():
   b=np.load(f);rg,ss,why=reader.validate(sym,d,b)
   if rg:v=b;src="frozen_probe"
  if actual["trade"][di[d],ci[sym]]!=1:return None,"official_nontrade",False
  if v is None:
   b,rg,ss,why=reader.get(sym,d,allow_public=False)
   if rg:v=b;src=why
  if v is None and sym in extra:
   f,x=extra[sym];assert sha(f)==x["raw_sha"]
   if sym not in cache:
    z=reader.pq.read_table(f).to_pandas();z["date"]=z.timestamp.dt.strftime("%Y-%m-%d");cache[sym]={day:w for day,w in z.groupby("date")}
   b=reader.day_aggregate(cache[sym].get(d));rg,ss,why=reader.validate(sym,d,b)
   if rg:v=b;src="pinned_hf"
  if v is None and sym in public:
   for f,x in public[sym]:
    if not x["start"]<=d<=x["end"]:continue
    assert sha(f)==x["sha256"];z=pd.read_csv(f,dtype={"time":str,"code":str});b=reader.day_aggregate(z[z.date==d]);rg,ss,why=reader.validate(sym,d,b)
    if rg:v=b;src="public_frozen";break
  if v is None and a.allow_public:
   b,rg,ss,why=reader.get(sym,d,allow_public=True)
   if rg:v=b;src="new_public"
  if v is None:return None,"unknown",False
  rg,ss,why=reader.validate(sym,d,v);assert rg
  return v,src,ss
 try:
  for e in E.sort_values("date").itertuples():
   j=di[e.date];c=e.trigger;div,split,_=act[c].get(e.date,(0.,1.,None));rf=(cl[c].iloc[j-1]-div)/split;bm=math.log(float(bars[c][j,5,3])/rf);assert q[c][j]
   pd0=allD[j:j+60];er=np.log(older[c]).diff().reindex(pd0).to_numpy() if j<60 else np.log(adj[c]).diff().reindex(pd0).to_numpy();assert np.isfinite(er).all()
   z=T[T.date==e.date].sort_values("rank");sub=[];unknown=False
   for x in z.itertuples():
    k=ci[x.symbol];u=close[j:j+60,k];v=ref[j:j+60,k];g=np.isfinite(u)&np.isfinite(v)&(u>0)&(v>0)&(trade[j:j+60,k]==1)&(st[j:j+60,k]==0)
    zret=np.log(u[g]/v[g]);er2=er[g];be=float(np.cov(zret,er2,ddof=1)[0,1]/np.var(er2,ddof=1)) if len(er2)>=40 and np.var(er2)>0 else np.nan
    bar,source,strict=quote(x.symbol,e.date,e.folder);price=np.nan;volume=np.nan;res=np.nan;eligible=False;h=""
    if bar is None:
     if source!="official_nontrade":unknown=True
    else:
     price=float(bar[5,3]);volume=float(bar[5,4]);vw=bar[5,5]/volume if volume>0 else np.nan
     if volume>0 and not bar[5,2]-.011<=vw<=bar[5,1]+.011:unknown=True;source="invalid_signal_vwap"
     else:
      eligible=bool(volume>0 and 3<price<90 and abs(price/x.ref-1)<.093 and np.isfinite(be))
      if eligible:res=math.log(price/x.ref)-be*bm
      f=sig/f"{x.symbol}_{e.date}.npy"
      if f.exists():assert np.array_equal(np.load(f),bar)
      else:np.save(f,bar)
      h=sha(f)
    t=dict(date=e.date,mode=e.mode,group=e.group,trigger=c,folder=e.folder,rank=x.rank,symbol=x.symbol,price=price,volume=volume,reference=x.ref,beta=be,beta_n=int(g.sum()),market_log=bm,residual=res,eligible=eligible,source=source,strict=strict,sha=h);rows.append(t);sub.append(t)
   w=pd.DataFrame(sub);w=w[w.eligible];n=len(w);b=B[B.date==e.date].iloc[0]
   if unknown or n<5:blocked.append(dict(date=e.date,mode=e.mode,reason="unknown_quote" if unknown else "fewer_than_five_eligible",eligible=n));continue
   for pol,ascending in (("strong_residual",False),("weak_residual",True)):
    p0=w.sort_values(["residual","rank","symbol"],ascending=[ascending,True,True]).head(5).symbol.tolist();targets.append(dict(date=e.date,mode=e.mode,group=e.group,trigger=c,arm=pol,capital=30000,picks=" ".join(p0),baseline=b.picks,changed=set(p0)!=set(b.picks.split())))
 finally:reader.close()
 R=pd.DataFrame(rows);T0=pd.DataFrame(targets);B0=pd.DataFrame(blocked);R.to_csv(o/"signal_audit.csv",index=False);T0.to_csv(o/"resolved_targets.csv",index=False);B0.to_csv(o/"blocked.csv",index=False)
 (o/"rank_proof.json").write_text(json.dumps(dict(events=len(E),prefix_rows=len(R),unknown_quotes=int(R.source.eq("unknown").sum()),resolved_dates=T0.date.nunique() if len(T0) else 0,blocked_dates=len(B0),baseline_sha=sha(o/"baseline_targets.csv"),candidate_sha=sha(o/"candidate_prefix.csv"),signal_audit_sha=sha(o/"signal_audit.csv")),indent=2))
 print("groups",len(E),"resolved",T0.date.nunique() if len(T0) else 0,"blocked",len(B0),"unknown",int(R.source.eq("unknown").sum()));print(B0.to_string(index=False))
if __name__=="__main__":main()

