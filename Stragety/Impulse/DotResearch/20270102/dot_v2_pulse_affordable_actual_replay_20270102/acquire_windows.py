"""Freeze resolved targets with explicit blocked groups before any holding path
evaluation. Local actual full-window data only; no fabricated missing days."""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import pandas as pd,numpy as np
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--freeze-resolved",action="store_true");a=p.parse_args();r=a.root;o=a.out
 f=o/"actual_targets.csv";h=o/"actual_targets_hash.json"
 if not f.exists():
    if not a.freeze_resolved:raise RuntimeError("Explicit pre-outcome freeze of resolved groups required")
    X=pd.read_csv(o/"resolved_targets_partial.csv");X["policy"]="affordable";X.to_csv(f,index=False);h.write_text(json.dumps(dict(sha256=sha(f),quote_sha=sha(o/"quote_audit.csv"),rank_sha=sha(o/"rank_freeze.csv"),groups=len(X),blocked_sha=sha(o/"blocked_groups.csv"),blocked=len(pd.read_csv(o/"blocked_groups.csv"))),indent=2))
 H=json.loads(h.read_text());assert sha(f)==H["sha256"] and sha(o/"quote_audit.csv")==H["quote_sha"]
 X=pd.read_csv(f);Q=pd.read_csv(o/"quote_audit.csv",dtype={"symbol":str});Q=Q[Q.eligible]
 original=r/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(original/"matrix_manifest.csv");reco=r/"dot_v2_recovered_official_status_20270102";G=pd.read_csv(reco/"group_coverage.csv");J=pd.read_csv(reco/"recovered_manifest.csv")
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();actual={x:A[x] for x in ("open","high","low","close","preclose","volume","amount","trade","st")}
 m=mod(r/"dot_v2_residual_dip_actual_legacy_guard_20270102"/"acquire.py","verified");reader=m.Sources(r,o,actual,D,C)
 extras={}
 for path in [r/"dot_v2_residual_dip_extra_hf_20270102",r/"dot_v2_residual_dip_extra_hf_stage2_20270102",o/"extra_hf",o/"holding_hf"]:
    mf=path/"manifest.json"
    if mf.exists():
      for v in json.loads(mf.read_text()):
        if "raw_sha" in v:extras[v["symbol"]]=(path,v)
 ths={}
 for thsdir in (o/"extra_ths",o/"extra_ths_window"):
    if (thsdir/"manifest.json").exists():
      for x in json.loads((thsdir/"manifest.json").read_text()):
        if x["rows"]:ths[(x["symbol"],x["date"])]=(thsdir,x)
 cache={};verified={}
 def find(sym,d):
    key=(sym,d)
    if key in verified:return verified[key]
    b,reg,strict,source=reader.get(sym,d,allow_public=False)
    if not reg and source!="official_nontrade" and sym in extras:
      path,x=extras[sym]
      if sym not in cache:
        f=path/(sym+".parquet");assert sha(f)==x["raw_sha"];z=reader.pq.read_table(f).to_pandas();z["date"]=z.timestamp.dt.strftime("%Y-%m-%d");cache[sym]={d0:t for d0,t in z.groupby("date")}
      b=reader.day_aggregate(cache[sym].get(d));reg,strict,_=reader.validate(sym,d,b)
      if reg:source="extra_hf"
    if not reg and source!="official_nontrade" and key in ths:
      thsdir,x=ths[key];f=thsdir/x["file"];assert sha(f)==x["raw_sha"];v=json.loads(f.read_bytes())["data"]["quote_data"][0]["value"];t=pd.DataFrame(v,columns=["time","open","high","low","close","volume","turnover"]);t["timestamp"]=pd.to_datetime(t.time,unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.tz_localize(None);t=t[t.timestamp.dt.strftime("%Y-%m-%d")==d]
      b=reader.day_aggregate(t);reg,strict,_=reader.validate(sym,d,b)
      if reg:source="extra_ths"
    verified[key]=(b,reg,strict,source);return verified[key]
 out=o/"matrices";out.mkdir(exist_ok=True);rows=[];coverage=[]
 for e in X.itertuples():
    p=M[(M.date==e.date)&(M.group==e.group)].iloc[0];g=G[(G.date==e.date)&(G.group==e.group)&(G.gate=="regular")].iloc[0]
    if g.recovered:
      v=J[(J.date==e.date)&(J.group==e.group)&(J.gate=="regular")].iloc[0];pf=reco/v.file;ph=v.sha256
    else:pf=original/"matrices"/p.file;ph=p.sha
    assert sha(pf)==ph
    v=np.load(pf);days=v["dates"].tolist();oldcodes=v["codes"].tolist();symbols=e.picks.split();codes=["510300"]+[c[3:] for c in symbols];n=len(days);j=np.array([reader.di[d] for d in days]);b=np.full((n,48,6,6),np.nan,np.float32);price=np.full((n,6),np.nan);ref=price.copy();active=np.zeros((n,6),bool);st=active.copy();obs=active.copy();rg=active.copy();ss=active.copy()
    for key,z in [("bars",b),("price",price),("reference",ref),("active",active),("st",st),("observed",obs),("quality",rg)]:
      if key=="bars":z[:,:,0,:]=v[key][:,:,0,:]
      else:z[:,0]=v[key][:,0]
    ss[:,0]=rg[:,0]
    unchanged=e.original==" ".join(c[3:] for c in symbols)
    for k,sym in enumerate(symbols,1):
      kk=reader.ci[sym];price[:,k]=actual["close"][j,kk];ref[:,k]=actual["preclose"][j,kk];active[:,k]=actual["trade"][j,kk]==1;st[:,k]=actual["st"][j,kk]==1
      oi=oldcodes.index(sym[3:]) if sym[3:] in oldcodes else None
      if oi is not None:
        assert np.allclose(price[:,k],v["price"][:,oi],equal_nan=True,atol=.0051) and np.allclose(ref[:,k],v["reference"][:,oi],equal_nan=True,atol=.0051)
      for t,dt in enumerate(days):
        if oi is not None and v["quality"][t,oi]:
          z=v["bars"][t,:,oi,:];reg=True;_,strict,_=reader.validate(sym,dt,z);source="original_exact"
          if t==0:
            q=Q[(Q.date==dt)&(Q.group==e.group)&(Q.capital==e.capital)&(Q.symbol==sym)];assert len(q)==1 and abs(z[5,3]-q.price.iloc[0])<=.0051
        elif t==0:
          sf=o/"signal_bars"/f"{sym}_{dt}.npy";q=Q[(Q.date==dt)&(Q.group==e.group)&(Q.capital==e.capital)&(Q.symbol==sym)];assert len(q)==1 and sha(sf)==q.bar_sha.iloc[0];z=np.load(sf);reg,strict,_=reader.validate(sym,dt,z);assert reg;source="frozen_signal"
        else:z,reg,strict,source=find(sym,dt)
        if z is not None:b[t,:,k,:]=z;obs[t,k]=True;rg[t,k]=reg;ss[t,k]=strict
        coverage.append(dict(event=e.date,group=e.group,capital=e.capital,code=sym,day=dt,active=active[t,k],regular=rg[t,k],strict=ss[t,k],source=source))
    clean=bool((rg[:,1:]|~active[:,1:]).all() and rg[0,0]);strict_clean=bool((ss[:,1:]|~active[:,1:]).all() and ss[0,0])
    f=out/f"{e.date}_{e.group}_{e.capital}.npz";np.savez_compressed(f,dates=np.array(days),codes=np.array(codes),bars=b,price=price,reference=ref,active=active,st=st,observed=obs,quality=rg,strict=ss)
    rows.append(dict(date=e.date,group=e.group,capital=e.capital,mode=e.mode,unchanged=unchanged,original_clean=bool(g.combined_clean),file=f.name,sha=sha(f),clean=clean,strict_clean=strict_clean,parent_sha=ph))
    pd.DataFrame(rows).to_csv(o/"matrix_manifest.csv",index=False);pd.DataFrame(coverage).to_csv(o/"daily_coverage.csv",index=False)
 reader.close();v=pd.DataFrame(rows);print(v.groupby(["capital","mode","clean","strict_clean"]).size().to_string())
if __name__=="__main__":main()
