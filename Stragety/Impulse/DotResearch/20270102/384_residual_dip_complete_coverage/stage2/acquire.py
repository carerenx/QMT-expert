"""Acquire/verify actual signal-minute then holding-window stock fixtures
for previously frozen residual-dip ranked candidates. Offline analysis,
public market-data API only. No brokerage or trading access."""
from pathlib import Path
import argparse,hashlib,json,time,sys,socket,zipfile,io,importlib.util
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
MINUTE=np.r_[570:691,781:901]
def sha(b):return hashlib.sha256(b).hexdigest()
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
class Sources:
 def __init__(self,root,out,official,dates,codes):
    self.root=root;self.out=out;self.A=official;self.D=dates;self.C=codes
    self.di={d:j for j,d in enumerate(dates)};self.ci={c:k for k,c in enumerate(codes)}
    sys.path.insert(0,str(root/"lib"));import pyarrow.parquet as pq
    self.pq=pq
    self.native={}
    for d in ["v64/data","v73/E/data","v73/F/data","v73/C/data","v73/D/data","v84/data","audit72/peer/data"]:
        for f in (root/d).glob("*.pq"):self.native.setdefault(f.stem,f)
    self.zip=zipfile.ZipFile(root/"dot_12h_final_acceptance_20270102/raw_evidence/DotResearch_20270102_dynamic_281_stock_actual_windows.zip")
    self.hf_names=set(self.zip.namelist());self.hf_cache={}
    self.extra_root=root/"dot_v2_residual_dip_extra_hf_20270102"
    self.extra={x["symbol"]:x for x in json.loads((self.extra_root/"manifest.json").read_text()) if "raw_sha" in x}
    self.extra_cache={}
    self.stage2_root=root/"dot_v2_residual_dip_extra_hf_stage2_20270102"
    self.stage2={x["symbol"]:x for x in json.loads((self.stage2_root/"manifest.json").read_text()) if "raw_sha" in x}
    self.stage2_cache={}
    prior2=pd.read_csv(out/"stage1_daily_coverage.csv",dtype={"code":str})
    self.stage2_needed=set(zip(prior2[~prior2.regular&prior2.active].code,prior2[~prior2.regular&prior2.active].day))
    prior=pd.read_csv(root/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"daily_coverage.csv",dtype={"code":str})
    self.prior_good=set(zip(prior[prior.regular].code,prior[prior.regular].day))
    self.old_root=root/"dot_historical_constituent_true_5m_source_20270102"
    self.old={}
    for x in json.loads((self.old_root/"source_manifest.json").read_text()):self.old.setdefault(x["symbol"],[]).append(x)
    self.old_cache={};self.minute_cache={};self.native_hash={}
    self.public=None;self.public_cache={};self.source_rows=[];self.raw=out/"raw_public";self.raw.mkdir(exist_ok=True)
    self.public_files=out/"public_manifest.json"
    self.public_meta=json.loads(self.public_files.read_text()) if self.public_files.exists() else []
    self.verified={}
 def day_aggregate(self,w):
    if w is None or not len(w):return None
    if "timestamp" in w:
        w=w.sort_values("timestamp")
        if len(w)!=241 or w.timestamp.duplicated().any():return None
        mi=w.timestamp.dt.hour*60+w.timestamp.dt.minute
        if not np.array_equal(mi.to_numpy(),MINUTE):return None
        w=w.copy();w["tick"]=np.where(mi<=690,np.maximum(575,570+((mi-570+4)//5)*5),780+((mi-780+4)//5)*5)
        g=w.groupby("tick").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("turnover","sum"))
        if not np.array_equal(g.index.to_numpy(),GRID):return None
        return g.to_numpy(float)
    if len(w)!=48:return None
    tick=w.time.str[8:10].astype(int)*60+w.time.str[10:12].astype(int)
    if not np.array_equal(tick.to_numpy(),GRID):return None
    return w[["open","high","low","close","volume","amount"]].to_numpy(float)
 def validate(self,sym,date,b):
    j=self.di[date];k=self.ci[sym]
    if b is None:return False,False,"missing_grid"
    if self.A["trade"][j,k]!=1:return False,False,"not_active"
    ref=self.A["preclose"][j,k]
    if not np.isfinite(ref) or ref<=0:return False,False,"bad_reference"
    vw=np.divide(b[:,5],b[:,4],out=np.full(48,np.nan),where=b[:,4]>0)
    if (~np.isfinite(b).all(1)|(b[:,4]<0)|(b[:,1]<b[:,2])).any():return False,False,"invalid_bar"
    # VWAP outliers remain barred at execution by Study368.valid, not a full-day rejection when official daily OHLC/totals reconcile.
    v=float(self.A["volume"][j,k]);amount=float(self.A["amount"][j,k])
    ce=abs(b[-1,3]-self.A["close"][j,k]);ve=abs(b[:,4].sum()/max(v,1)-1);ae=abs(b[:,5].sum()/max(amount,1)-1)
    hl=max(abs(b[:,1].max()-self.A["high"][j,k]),abs(b[:,2].min()-self.A["low"][j,k]))
    op=abs(b[0,0]-self.A["open"][j,k])
    regular=bool(ce<=.0051 and ve<=.01 and ae<=.01)
    strict=regular and hl<=.0051 and op<=.0051
    return regular,strict,"strict" if strict else "regular" if regular else "daily_conflict"
 def local_window(self,sym,a,b):
    c=sym[3:];p=self.native.get(c)
    if p is None:return
    # Request window from parquet row-group filtering, retain just these days.
    key=(sym,a,b)
    if key in self.minute_cache:return
    start=pd.Timestamp(a);end=pd.Timestamp(b)+pd.Timedelta(days=1)
    try:
      t=self.pq.read_table(p,filters=[("timestamp",">=",start.to_pydatetime()),("timestamp","<",end.to_pydatetime())],columns=["timestamp","open","high","low","close","volume","turnover"]).to_pandas()
    except Exception:t=pd.DataFrame()
    self.minute_cache[key]={d:w for d,w in t.groupby(t.timestamp.dt.strftime("%Y-%m-%d"))} if len(t) else {}
 def native_day(self,sym,d):
    for (s,a,b),v in self.minute_cache.items():
        if s==sym and a<=d<=b:return v.get(d)
    self.local_window(sym,d,d)
    return self.minute_cache.get((sym,d,d),{}).get(d)
 def hf_day(self,sym,d):
    if "windows/"+sym+".parquet" not in self.hf_names:return None
    if sym not in self.hf_cache:
        q=self.pq.read_table(io.BytesIO(self.zip.read("windows/"+sym+".parquet"))).to_pandas()
        self.hf_cache[sym]={a:t for a,t in q.groupby("date")}
    return self.hf_cache[sym].get(d)
 def extra_day(self,sym,d):
    if sym not in self.extra or (sym,d) in self.prior_good:return None
    if sym not in self.extra_cache:
        f=self.extra_root/(sym+".parquet");meta=self.extra[sym]
        assert sha(f.read_bytes())==meta["raw_sha"]
        q=self.pq.read_table(f).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d")
        self.extra_cache[sym]={a:t for a,t in q.groupby("date")}
    return self.extra_cache[sym].get(d)
 def stage2_day(self,sym,d):
    if sym not in self.stage2 or (sym,d) not in self.stage2_needed:return None
    if sym not in self.stage2_cache:
        f=self.stage2_root/(sym+".parquet");meta=self.stage2[sym]
        assert sha(f.read_bytes())==meta["raw_sha"]
        q=self.pq.read_table(f).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d")
        self.stage2_cache[sym]={a:t for a,t in q.groupby("date")}
    return self.stage2_cache[sym].get(d)
 def old_day(self,sym,d):
    for x in self.old.get(sym,[]):
        if x["start"]<=d<=x["end"] and x["rows"]:
            f=self.old_root/"raw"/x["file"]
            if f not in self.old_cache:
                assert sha(f.read_bytes())==x["sha"]
                q=pd.read_csv(f,dtype={"code":str,"time":str})
                self.old_cache[f]={a:t for a,t in q.groupby("date")}
            if d in self.old_cache[f]:return self.old_cache[f][d]
    return None
 def public_login(self):
    if self.public is not None:return
    sys.path.insert(0,str(self.root/"dot_baostock_status_20270102/lib"));socket.setdefaulttimeout(40)
    import baostock as bs
    # Fail closed on EOF; do not loop or retry on denial.
    class EOFCheckedSocket(socket.socket):
        def recv(self,*a,**kw):
            b=super().recv(*a,**kw)
            if not b:raise ConnectionError("public source EOF")
            return b
    socket.socket=EOFCheckedSocket
    x=bs.login();assert x.error_code=="0",x.error_msg
    self.public=bs
 def public_window(self,sym,a,b):
    key=(sym,a,b)
    if key in self.public_cache:return
    f=self.raw/f"{sym}_{a}_{b}.csv"
    if f.exists():
        q=pd.read_csv(f,dtype={"code":str,"time":str})
        expected=[x for x in self.public_meta if x["file"]==f.name]
        assert expected and expected[-1]["sha256"]==sha(f.read_bytes())
    else:
        self.public_login();fields="date,time,code,open,high,low,close,volume,amount,adjustflag"
        z=self.public.query_history_k_data_plus(sym,fields,start_date=a,end_date=b,frequency="5",adjustflag="3");rows=[]
        while z.error_code=="0" and z.next():rows.append(z.get_row_data())
        assert z.error_code=="0",(sym,a,b,z.error_code,z.error_msg)
        q=pd.DataFrame(rows,columns=z.fields if len(z.fields) else fields.split(","))
        q.to_csv(f,index=False);self.public_meta.append(dict(symbol=sym,start=a,end=b,file=f.name,sha256=sha(f.read_bytes()),rows=len(q)))
        self.public_files.write_text(json.dumps(self.public_meta,indent=2));time.sleep(1.5)
        print("public",sym,a,b,"rows",len(q),flush=True)
    assert not q.duplicated(["date","time"]).any()
    self.public_cache[key]={d:w for d,w in q.groupby("date")}
 def public_day(self,sym,d):
    for (s,a,b),v in self.public_cache.items():
        if s==sym and a<=d<=b:return v.get(d)
    self.public_window(sym,d,d);return self.public_cache[(sym,d,d)].get(d)
 def get(self,sym,d,allow_public=True):
    key=(sym,d)
    if key in self.verified:return self.verified[key]
    j=self.di[d];k=self.ci[sym]
    if self.A["trade"][j,k]!=1:
        return None,False,False,"official_nontrade"
    # Fixed preference exact official OHLC 1m sources then public 5m. Regular
    # valid 5m cached fallback allowed if no exact local/HF source.
    fallback=None
    for name,fn in [("native_1m",self.native_day),("hf_1m",self.hf_day),("cached_baostock5m",self.old_day),("extra_hf_1m",self.extra_day),("stage2_hf_1m",self.stage2_day)]:
        b=self.day_aggregate(fn(sym,d));reg,strict,reason=self.validate(sym,d,b)
        if strict:
            x=(b,reg,strict,name);self.verified[key]=x;return x
        if reg and fallback is None:fallback=(b,reg,strict,name)
    if fallback is not None:self.verified[key]=fallback;return fallback
    if not allow_public:return None,False,False,"no_verified_local"
    b=self.day_aggregate(self.public_day(sym,d));reg,strict,reason=self.validate(sym,d,b)
    if reg:
        x=(b,reg,strict,"public_baostock5m");self.verified[key]=x;return x
    return None,False,False,"public_"+reason
 def close(self):
    if self.public is not None:self.public.logout()
    self.zip.close()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");p.add_argument("--phase",choices=["signals","windows","both"],default="both");a=p.parse_args();r=a.root;o=a.out;o.mkdir(parents=True,exist_ok=True)
 rank=o/"rank_freeze.csv";freeze=json.loads((o/"rank_freeze.json").read_text());assert sha(rank.read_bytes())==freeze["sha256"]
 R=pd.read_csv(rank,dtype={"code":str});A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist()
 # Load arrays once, no per-day decompression.
 actual={k:A[k] for k in ["open","high","low","close","preclose","volume","amount","trade","st"]}
 reader=Sources(r,o,actual,D,C)
 signal_meta=[];targets=[];failed=[];signal_bars={}
 signal_manifest=o/"signal_manifest.csv";target_file=o/"actual_targets.csv";target_hash=o/"actual_targets_hash.json";freeze_dir=o/"signal_bars";freeze_dir.mkdir(exist_ok=True)
 try:
  if a.phase in ("signals","both") and not (o/"legacy_target_hash.json").exists():
   old_targets=pd.read_csv(target_file);old_signals=pd.read_csv(signal_manifest,dtype={"symbol":str});targets=old_targets.to_dict("records")
   valid_keys=set(zip(old_targets.date,old_targets.group,old_targets.policy))
   signal_meta=old_signals[[k in valid_keys for k in zip(old_signals.date,old_signals.group,old_signals.policy)]].to_dict("records")
   for (date,group,arm),g in R.groupby(["date","group","policy"],sort=True):
    if (date,group,arm) in valid_keys:continue
    picks=[];stop=False
    for z in g.sort_values("rank").itertuples():
        b,reg,strict,src=reader.get(z.symbol,date)
        if src=="official_nontrade":eligible=False;reason=src;price=vol=np.nan
        elif not reg:
            eligible=False;reason="unverified_rank_"+src;price=vol=np.nan;stop=True
        else:
            price=float(b[5,3]);vol=float(b[5,4]);vwap=b[5,5]/vol if vol>0 else np.nan
            if vol>0 and not b[5,2]-.011<=vwap<=b[5,1]+.011:eligible=False;stop=True
            else:eligible=bool(vol>0 and 3<price<90 and abs(price/z.ref-1)<.093)
            reason="eligible" if eligible else "unverified_signal_vwap" if stop else "quote_invalid_price_volume"
        rec=dict(date=date,group=group,policy=arm,rank=z.rank,symbol=z.symbol,source=src,quote=price,volume=vol,strict=strict,eligible=eligible,reason=reason)
        signal_meta.append(rec)
        if eligible:
            picks.append(z.symbol)
            sf=freeze_dir/f"{z.symbol}_{date}.npy"
            if sf.exists():assert np.array_equal(np.load(sf),b)
            else:np.save(sf,b)
            rec["bar_sha256"]=sha(sf.read_bytes())
        if stop or len(picks)==5:break
    if len(picks)==5 and not stop:targets.append(dict(date=date,group=group,policy=arm,picks=" ".join(picks),known_old=bool(g.known_old.iloc[0])))
    else:failed.append(dict(date=date,group=group,policy=arm,selected=len(picks),reason=signal_meta[-1]["reason"]))
    pd.DataFrame(signal_meta).to_csv(signal_manifest,index=False);pd.DataFrame(targets).to_csv(target_file,index=False);pd.DataFrame(failed).to_csv(o/"failed_signal_groups.csv",index=False)
    print("signal groups",len(targets),"blocked",len(failed),"last",date,arm,flush=True)
   target_hash.write_text(json.dumps(dict(groups=len(targets),blocked=len(failed),sha256=sha(target_file.read_bytes()),signal_sha256=sha(signal_manifest.read_bytes()))))
   (o/"legacy_target_hash.json").write_bytes(target_hash.read_bytes())
  if a.phase=="signals":return
  # Futures requested only after all signal targets have frozen hash.
  f=json.loads(target_hash.read_text());assert sha(target_file.read_bytes())==f["sha256"] and sha(signal_manifest.read_bytes())==f["signal_sha256"]
  T=pd.read_csv(target_file);S=pd.read_csv(signal_manifest,dtype={"symbol":str})
  loader=mod(a.loader,"verified");cl,adj,eb,ea,eq,audit=loader.load(r)
  refE=cl["510300"].to_numpy().copy()
  for j in range(1,len(D)):
    cash,split,_=ea["510300"].get(D[j],(0.,1.,""));refE[j]=(cl["510300"].iloc[j-1]-cash)/split
  matrices=o/"matrices";matrices.mkdir(exist_ok=True);manifest=[];coverage=[]
  priorM=pd.read_csv(o/"stage1_matrix_manifest.csv")
  priorC=pd.read_csv(o/"stage1_daily_coverage.csv")
  for ev in T.itertuples():
    pm=priorM[(priorM.date==ev.date)&(priorM.group==ev.group)&(priorM.policy==ev.policy)]
    assert len(pm)==1
    pc=priorC[(priorC.event==ev.date)&(priorC.group==ev.group)&(priorC.policy==ev.policy)]
    if not ((pc.active)&(~pc.regular)).any():
      row=pm.iloc[0].to_dict();assert sha((matrices/row["file"]).read_bytes())==row["sha"]
      manifest.append(row);coverage.extend(pc.to_dict("records"))
      pd.DataFrame(manifest).to_csv(o/"matrix_manifest.csv",index=False);pd.DataFrame(coverage).to_csv(o/"daily_coverage.csv",index=False)
      continue
    j0=reader.di[ev.date];days=D[j0:j0+18];symbols=ev.picks.split();codes=["510300"]+[c[3:] for c in symbols];n=len(days);z=np.full((n,48,6,6),np.nan,np.float32);price=np.full((n,6),np.nan);ref=price.copy();active=np.zeros((n,6),bool);st=active.copy();obs=active.copy();reg=active.copy();strict=active.copy()
    J=np.arange(j0,j0+n);z[:,:,0,:]=eb["510300"][J];price[:,0]=cl["510300"].iloc[J];ref[:,0]=refE[J];active[:,0]=True;obs[:,0]=True;reg[:,0]=eq["510300"][J];strict[:,0]=reg[:,0]
    for k,sym in enumerate(symbols,1):
      reader.local_window(sym,days[0],days[-1]);kk=reader.ci[sym]
      price[:,k]=actual["close"][J,kk];ref[:,k]=actual["preclose"][J,kk];active[:,k]=actual["trade"][J,kk]==1;st[:,k]=actual["st"][J,kk]==1
      # Check all local sources first, if any active holding dates missing,
      # retrieve the public contiguous window once.
      missing=[]
      for i,dt in enumerate(days):
        if i==0 or not active[i,k]:continue
        b,rg,ss,src=reader.get(sym,dt,allow_public=False)
        if not rg:missing.append(dt)
      if missing:reader.public_window(sym,missing[0],missing[-1])
      for i,dt in enumerate(days):
        if i==0:
          sf=freeze_dir/f"{sym}_{dt}.npy";rec=S[(S.date==dt)&(S.group==ev.group)&(S.policy==ev.policy)&(S.symbol==sym)&S.eligible];assert len(rec)==1 and sha(sf.read_bytes())==rec.iloc[0].bar_sha256
          b=np.load(sf);rg,ss,_=reader.validate(sym,dt,b);assert rg;src=str(rec.iloc[0].source)
        else:b,rg,ss,src=reader.get(sym,dt)
        if b is not None:z[i,:,k,:]=b;obs[i,k]=True;reg[i,k]=rg;strict[i,k]=ss
        coverage.append(dict(event=ev.date,group=ev.group,policy=ev.policy,code=sym,day=dt,active=bool(active[i,k]),regular=bool(reg[i,k]),strict=bool(strict[i,k]),source=src))
    clean=bool((reg[:,1:]|~active[:,1:]).all() and reg[:,0].all())
    strict_clean=bool((strict[:,1:]|~active[:,1:]).all() and strict[:,0].all())
    f=matrices/f"{ev.date}_{ev.group}_{ev.policy}.npz";np.savez_compressed(f,dates=np.array(days),codes=np.array(codes),bars=z,price=price,reference=ref,active=active,st=st,observed=obs,quality=reg,strict=strict)
    manifest.append(dict(date=ev.date,group=ev.group,policy=ev.policy,file=f.name,sha=sha(f.read_bytes()),clean=clean,strict_clean=strict_clean,known_old=ev.known_old))
    pd.DataFrame(manifest).to_csv(o/"matrix_manifest.csv",index=False);pd.DataFrame(coverage).to_csv(o/"daily_coverage.csv",index=False)
    print("matrix",ev.date,ev.policy,clean,strict_clean,flush=True)
 finally:reader.close()
if __name__=="__main__":main()


