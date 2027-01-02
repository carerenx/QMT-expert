"""Study 396 follow-up: real minute matched evaluation; no current-close selection."""
from pathlib import Path
import argparse,hashlib,json,importlib.util
from types import SimpleNamespace
import numpy as np,pandas as pd
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def mod(f):
 s=importlib.util.spec_from_file_location("execution",f);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def fixture(path,digest,gate,new=False):
 assert sha(path)==digest
 with np.load(path) as a:
  qual=a["strict"] if new and gate=="strict" else a["quality"]
  return (a["dates"].tolist(),a["codes"].tolist(),a["bars"],a["observed"],qual,a["price"],a["reference"],a["active"],a["st"])
def exposure(f,e,daily):
 idx=[f[1].index(c) for c in e.picks.split()];p=f[5]
 return float(np.mean([np.asarray([int(x) for x in d["qty"].split()])@p[f[0].index(d["day"]),idx]/d["nav"] for d in daily])) if daily else 0.
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 t=o/"actual_targets.csv";proof=json.loads((o/"actual_targets_hash.json").read_text());assert sha(t)==proof["sha256"] and sha(o/"quote_audit.csv")==proof["quote_sha"] and sha(o/"rank_freeze.csv")==proof["rank_sha"]
 T=pd.read_csv(t);M=pd.read_csv(o/"matrix_manifest.csv");assert len(T)==len(M)==92 and M.clean.all();N=T.merge(M,on=["date","group","capital","mode"],validate="one_to_one")
 R0=r/"dot_historical_constituent_true_5m_source_20270102";R1=r/"dot_historical_constituent_true_5m_audit_20270102";R2=r/"dot_v2_recovered_official_status_20270102"
 oldt=pd.read_csv(R0/"frozen_targets.csv");oldm=pd.read_csv(R1/"matrix_manifest.csv");oldt=oldt.merge(oldm,on=["date","group"],validate="one_to_one");G=pd.read_csv(R2/"group_coverage.csv");J=pd.read_csv(R2/"recovered_manifest.csv")
 hist=pd.read_csv(R2/"combined_paths.csv");hist=hist[hist.policy=="base"];D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:j for j,d in enumerate(D)}
 pr=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));extra=json.loads((o/"additional_issuer_proof.json").read_text());action={(x["code"],x["ex"]):x for x in pr+extra};assert len(action)==len(pr)+len(extra)
 kernel=mod(o/"execution.py");rows=[];orders=[];daily=[];issues=[];checks=[];skips=[];pairs=[];exact=0;unc_exact=0;unc_total=0
 for e in N.itertuples():
  ev0=oldt[(oldt.date==e.date)&(oldt.group==e.group)].iloc[0];old=ev0.picks;new=" ".join(c[3:] for c in e.picks.split());assert old==e.original and ev0.state_pool==e.group and bool(ev0.fresh)
  ev=SimpleNamespace(**{**ev0.to_dict(),"picks":new})
  for gate in ("regular","strict"):
   if gate=="strict" and not e.strict_clean:skips.append(dict(date=e.date,group=e.group,capital=e.capital,gate=gate,reason="new_strict_incomplete"));continue
   v=G[(G.date==e.date)&(G.group==e.group)&(G.gate==gate)].iloc[0]
   fn=fixture(o/"matrices"/e.file,e.sha,gate,new=True)
   fb=None
   if v.combined_clean:
    if v.old_clean:f=R1/"matrices"/ev0.file;h=ev0.sha
    else:
     z=J[(J.date==e.date)&(J.group==e.group)&(J.gate==gate)].iloc[0];f=R2/z.file;h=z.sha256
    fb=fixture(f,h,gate)
   else:skips.append(dict(date=e.date,group=e.group,capital=e.capital,gate=gate,reason="baseline_actual_coverage_incomplete"))
   for sc in ("normal","joint"):
    def run(which,fx,event):
     x,b,d,i,c=kernel.run(fx,event,e.capital,sc,"base",action,D)
     for z in [x]+b+d+i+c:z["gate"]=gate;z["arm"]=which;z["same_target"]=new==old
     x["mean_stock_exposure"]=exposure(fx,event,d);x["buy_notional"]=sum(z["qty"]*z["price"] for z in b if z["side"]==1);x["fee_total"]=sum(z["fee"] for z in b);x["target_changed"]=new!=old
     rows.append(x);orders.extend(b);daily.extend(d);issues.extend(i);checks.extend(c);return x
    x=run("affordable",fn,ev)
    if fb is None:continue
    y=run("baseline",fb,SimpleNamespace(**ev0.to_dict()))
    v0=hist[(hist.date==e.date)&(hist.group==e.group)&(hist.capital==e.capital)&(hist.scenario==sc)&(hist.gate==gate)]
    assert len(v0)==1
    for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(float(y[n])-float(v0.iloc[0][n]))<1e-8,(e.date,e.group,e.capital,sc,gate,n,y[n],v0.iloc[0][n])
    exact+=1
    if new==old:
     unc_total+=1
     uc=all(abs(float(x[n])-float(y[n]))<1e-8 for n in ("ret","marked_dd","firstseats","orders","cash"))
     unc_exact+=int(uc)
     if not uc:print("unchanged source variation",e.date,e.capital,sc,gate,x["ret"]-y["ret"],flush=True)
    if x["settled"] and y["settled"]:pairs.append(dict(date=e.date,group=e.group,capital=e.capital,scenario=sc,gate=gate,mode=e.mode,changed=new!=old,base=y["ret"],new=x["ret"],delta=x["ret"]-y["ret"],dd_delta=x["marked_dd"]-y["marked_dd"],seats_delta=x["firstseats"]-y["firstseats"],exposure_delta=x["mean_stock_exposure"]-y["mean_stock_exposure"],fee_delta=x["fee_total"]-y["fee_total"],buy_notional_delta=x["buy_notional"]-y["buy_notional"]))
    else:skips.append(dict(date=e.date,group=e.group,capital=e.capital,gate=gate,scenario=sc,reason="unsettled_pair_retained"))
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);C=pd.DataFrame(checks);P=pd.DataFrame(pairs);assert (C.max_error<1e-6).all() and (C.min_cash>=-1e-6).all()
 for n,v in [("results",R),("orders",O),("daily",pd.DataFrame(daily)),("checks",C),("issues",pd.DataFrame(issues)),("skips",pd.DataFrame(skips)),("paired",P)]:v.to_csv(o/(n+".csv"),index=False)
 S=[]
 for changed,w in [("all",P),("changed",P[P.changed]),("unchanged",P[~P.changed])]:
  for k,v in w.groupby(["gate","capital","scenario","mode"]):
   for pe,d in [("all",v),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
    if not len(d):continue
    g=d.groupby("date")[["base","new","delta","dd_delta","seats_delta","exposure_delta","fee_delta","buy_notional_delta"]].mean()
    x=g.delta.to_numpy();bl=pd.DataFrame(dict(block=[di[i]//60 for i in g.index],r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));z=bl[ix].sum(1);z=z[:,0]/z[:,1]
    S.append(dict(subset=changed,gate=k[0],capital=k[1],scenario=k[2],mode=k[3],period=pe,dates=len(x),base=g.base.mean(),new=g.new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if len(x)>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),dd_delta=g.dd_delta.mean(),seats_delta=g.seats_delta.mean(),exposure_delta=g.exposure_delta.mean(),fee_delta=g.fee_delta.mean(),buy_notional_delta=g.buy_notional_delta.mean()))
 S=pd.DataFrame(S);S.to_csv(o/"paired_summary.csv",index=False)
 result=dict(target_groups=len(N),paths=len(R),settled=int(R.settled.sum()),fills=len(O),issues=len(issues),max_error=float(C.max_error.max()),baseline_exact=exact,unchanged_exact=unc_exact,unchanged_total=unc_total,pairs=len(P),all_source_sha=sha(o/"matrix_manifest.csv"),target_sha=sha(t))
 (o/"replay_proof.json").write_text(json.dumps(result,indent=2));print(S[(S.scenario=="joint")&(S.period.isin(["all","2024+"]))].round(5).to_string(index=False));print(result)
if __name__=="__main__":main()
