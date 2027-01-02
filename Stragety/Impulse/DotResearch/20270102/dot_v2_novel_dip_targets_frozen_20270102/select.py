"""Freeze and resolve affordable ranked targets from actual signal quotes.
Local-only first pass, no live brokerage, no future returns used.
"""
from pathlib import Path
import argparse,json,hashlib,math,importlib.util
import numpy as np,pandas as pd
def module(p,name):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def cost(q,ref):
 px=math.floor(min(q*1.01,ref*1.095)*100+1e-8)/100;g=100*px
 return g+max(5.,g*.0003)+g*(.00152+.001)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--probe-top",type=int,default=0);p.add_argument("--allow-public",action="store_true");a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 if (o/"target_freeze.json").exists():print("Target freeze immutable: no further selection");return
 src=r/"dot_historical_constituent_target_freeze_20270102"
 H=json.loads((o/"freeze.json").read_text());assert sha(o/"rank_freeze.csv")==H["rank_sha"] and sha(o/"event_freeze.csv")==H["event_sha"]
 T=pd.read_csv(o/"event_freeze.csv");R=pd.read_csv(o/"rank_freeze.csv",dtype={"code":str})
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();actual={x:A[x] for x in ("open","high","low","close","preclose","volume","amount","trade","st")}
 m=module(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py","verified")
 reader=m.Sources(r,o,actual,D,C)
 known={(x["symbol"],x["start"]):x for x in json.loads((src/"signal_only_manifest.json").read_text())};old_obs=pd.read_csv(src/"observed_rank.csv",dtype={"code":str});knownq={(x.date,x.group,x.code):x for x in old_obs.itertuples()}
 extras={}
 for path in [r/"dot_v2_residual_dip_extra_hf_20270102",r/"dot_v2_residual_dip_extra_hf_stage2_20270102",r/"dot_v2_pulse_affordable_rank_selection_20270102"/"extra_hf",r/"dot_v2_novel_mid_jump_affordable_20270102"/"extra_hf",r/"dot_v2_novel_large_jump_etf_validation_20270102"/"extra_hf",r/"dot_v2_recent_cross_jump_coverage_20270102"/"extra_hf",o/"extra_hf"]:
    mf=path/"manifest.json"
    if mf.exists():
      for x in json.loads(mf.read_text()):
        if "raw_sha" in x:extras[x["symbol"]]=(path,x)
 cache={};vals={};freeze=o/"signal_bars";freeze.mkdir(exist_ok=True)
 ths_dir=o/"extra_ths";ths_manifest=ths_dir/"manifest.json"
 ths={(x["symbol"],x["date"]):x for x in json.loads(ths_manifest.read_text()) if x["rows"]} if ths_manifest.exists() else {}
 def quote(sym,d,group):
    key=(sym,d)
    if key in vals:return vals[key]
    old=known.get(key);obs=knownq.get((d,group,sym[3:]));candidate=None
    if old and old["rows"]:
      f=reader.old_root/"raw"/old["file"];assert sha(f)==old["sha"];z=pd.read_csv(f,dtype={"time":str,"code":str})
      b=reader.day_aggregate(z);reg,strict,_=reader.validate(sym,d,b)
      if reg:candidate=(b,reg,strict,"frozen_original")
    if candidate is None:
      b,reg,strict,source=reader.get(sym,d,allow_public=False);candidate=(b,reg,strict,source)
      if not reg and source!="official_nontrade" and sym in extras:
        path,x=extras[sym]
        if sym not in cache:
          f=path/(sym+".parquet");assert sha(f)==x["raw_sha"];q=reader.pq.read_table(f).to_pandas();q["date"]=q.timestamp.dt.strftime("%Y-%m-%d");cache[sym]={a:t for a,t in q.groupby("date")}
        b=reader.day_aggregate(cache[sym].get(d));reg,strict,_=reader.validate(sym,d,b)
        if reg:candidate=(b,reg,strict,"extra_hf")
    if not candidate[1] and candidate[3]!="official_nontrade" and key in ths:
      x=ths[key];f=ths_dir/x["file"];assert sha(f)==x["raw_sha"]
      q=json.loads(f.read_bytes())["data"]["quote_data"][0]["value"]
      t=pd.DataFrame(q,columns=["time","open","high","low","close","volume","turnover"]);t["timestamp"]=pd.to_datetime(t.time,unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.tz_localize(None)
      b=reader.day_aggregate(t);reg,strict,_=reader.validate(sym,d,b)
      if reg:candidate=(b,reg,strict,"extra_ths1m")
    if not candidate[1] and candidate[3]!="official_nontrade" and a.allow_public:
      b0,rg0,ss0,src0=reader.get(sym,d,allow_public=True)
      if rg0:candidate=(b0,rg0,ss0,src0)
    b,reg,strict,source=candidate
    if reg and obs is not None and np.isfinite(obs.actual5m_price):
      if abs(float(b[5,3])-float(obs.actual5m_price))>.0051:reg=False;source="original_signal_price_conflict"
    price=float(b[5,3]) if reg else np.nan;vol=float(b[5,4]) if reg else np.nan
    if reg and vol>0:
      vw=b[5,5]/vol
      if not b[5,2]-.011<=vw<=b[5,1]+.011:reg=False;source="invalid_signal_vwap"
    h=""
    if reg:
      f=freeze/f"{sym}_{d}.npy"
      if f.exists():assert np.array_equal(np.load(f),b)
      else:np.save(f,b)
      h=sha(f)
    vals[key]=(reg,strict,source,price,vol,h);return vals[key]
 if a.probe_top:
    pr=[]
    for (d,g),w in R.groupby(["date","group"],sort=True):
      for x in w.head(a.probe_top).itertuples():
        reg,strict,source,price,vol,h=quote(x.symbol,d,g)
        if not reg and source!="official_nontrade":pr.append(dict(date=d,group=g,blocked_symbol=x.symbol,reason="unknown_quote",rank=x.rank))
    pd.DataFrame(pr).to_csv(o/"probe_missing.csv",index=False);reader.close();print("predeclared probe",a.probe_top,"missing",len(pr),"unique",len({x['blocked_symbol'] for x in pr}),flush=True);return
 rows=[];targets=[];blocks=[]
 for (date,grp),g in R.groupby(["date","group"],sort=True):
    e=T[(T.date==date)&(T.group==grp)].iloc[0];mode=e["mode"]
    for arm in ("baseline",):
      cap=30000;budget=cap/5;picks=[];blocked=False
      for z in g.itertuples():
        low=max(3.,z.ref*.907);reason="";price=vol=np.nan;source="";h="";eligible=False
        if arm=="affordable" and cost(low,z.ref)>budget:reason="provably_unaffordable_from_reference"
        else:
          reg,strict,source,price,vol,h=quote(z.symbol,date,grp)
          if source=="official_nontrade":reason="official_nontrade"
          elif not reg:reason="unknown_quote";blocked=True
          elif vol<=0 or not (3<price<90 and abs(price/z.ref-1)<.093):reason="original_quote_ineligible"
          elif arm=="affordable" and cost(price,z.ref)>budget:reason="known_unaffordable"
          else:reason="eligible";picks.append(z.symbol);eligible=True
        rows.append(dict(date=date,group=grp,mode=mode,capital=cap,arm=arm,rank=z.rank,symbol=z.symbol,ref=z.ref,budget=budget,price=price,volume=vol,source=source,reason=reason,eligible=eligible,bar_sha=h))
        if blocked or len(picks)==5:break
      if blocked or len(picks)<5:blocks.append(dict(date=date,group=grp,capital=cap,arm=arm,mode=mode,selected=len(picks),blocked_symbol=z.symbol,reason=reason,rank=z.rank))
      else:targets.append(dict(date=date,group=grp,mode=mode,capital=cap,arm=arm,picks=" ".join(picks)))
    pd.DataFrame(rows).to_csv(o/"quote_audit.csv",index=False);pd.DataFrame(targets).to_csv(o/"resolved_targets_partial.csv",index=False);pd.DataFrame(blocks).to_csv(o/"blocked_groups.csv",index=False)
 reader.close()
 if (o/"initial_local_targets.csv").exists():
    old=pd.read_csv(o/"initial_local_targets.csv");new=pd.DataFrame(targets);x=old.merge(new,on=["date","group","capital","mode","arm"],suffixes=("_old","_new"),validate="one_to_one")
    assert len(x)==len(old) and x.picks_old.eq(x.picks_new).all()
 print("groups",len(T),"resolved",len(targets),"blocked",len(blocks),"unique unknown symbols",len(set(v["blocked_symbol"] for v in blocks if v["reason"]=="unknown_quote")),flush=True)
if __name__=="__main__":main()




