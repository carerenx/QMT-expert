"""Actual frozen pulse synchrony preselected holding horizon experiment."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd
def module(path):
 s=importlib.util.spec_from_file_location("execution",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 m=module(Path(__file__).parent/"execution.py")
 T=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");source=r/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv");T=T.merge(M,on=["date","group"],validate="one_to_one")
 reco=r/"dot_v2_recovered_official_status_20270102";G=pd.read_csv(reco/"group_coverage.csv");J=pd.read_csv(reco/"recovered_manifest.csv");old=pd.read_csv(reco/"combined_paths.csv");old=old[old.policy=="base"]
 F=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=F[F.excluded_group==-1].date.tolist();di={d:j for j,d in enumerate(D)}
 proof=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));actions={(x["code"],x["ex"]):x for x in proof}
 S0=pd.read_csv(r/"dot_v2_market_synchrony_warmup_source_20270102"/"synchrony_extended.csv");S0=S0[S0.omit==-1].set_index("date");T["sync_state"]=T.prior.map(S0.state);assert T.sync_state.notna().all() and (T.prior<T.date).all();T[["date","prior","group","mode","sync_state"]].to_csv(o/"frozen_states.csv",index=False);state_sha=hashlib.sha256((o/"frozen_states.csv").read_bytes()).hexdigest();rows=[];orders=[];checks=[];issues=[];skips=[];man=[];exact=0;unchanged=0;prior_path={}
 for e in T.itertuples():
  for gate in ("regular","strict"):
    g=G[(G.date==e.date)&(G.group==e.group)&(G.gate==gate)];assert len(g)==1;z=g.iloc[0]
    if not z.combined_clean:skips.append(dict(date=e.date,group=e.group,gate=gate,fresh=e.fresh,reason="source_coverage"));continue
    if z.old_clean:f=source/"matrices"/e.file;sha=e.sha
    else:
      v=J[(J.date==e.date)&(J.group==e.group)&(J.gate==gate)];assert len(v)==1;f=reco/v.file.iloc[0];sha=v.sha256.iloc[0]
    fixture=m.fixture_from_file(f,sha);man.append(dict(date=e.date,group=e.group,gate=gate,sha=sha,file=str(f.relative_to(r))))
    for cap in (20000,30000,50000):
      for sc in ("normal","joint"):
       for policy in ("baseline","mapped","inverse","fixed_short"):
        long=12 if e.mode=="dip" else 3;short=6 if e.mode=="dip" else 2;is_short=(e.sync_state=="high" if e.mode=="dip" else e.sync_state=="low");h=long if policy=="baseline" else short if policy=="fixed_short" or (policy=="mapped" and is_short) or (policy=="inverse" and not is_short and e.sync_state!="unknown") else long;v,b,d,i,c=m.run(fixture,e,cap,sc,"base",actions,D,hold_override=h);v["hold_days"]=h;v["sync_state"]=e.sync_state;key=(e.date,e.group,gate,cap,sc);prior_path[key]=v if policy=="baseline" else prior_path[key]
        if policy=="baseline" and cap in (30000,50000):
          q=old[(old.date==e.date)&(old.group==e.group)&(old.gate==gate)&(old.capital==cap)&(old.scenario==sc)];assert len(q)==1,(e.date,e.group,gate,cap,sc)
          for n in ("ret","marked_dd","firstseats","orders","cash"):assert abs(float(v[n])-float(q.iloc[0][n]))<1e-8,(e.date,e.group,gate,cap,sc,n,v[n],q.iloc[0][n])
          exact+=1
        assert c[0]["max_error"]<1e-6 and c[0]["min_cash"]>=-1e-6
        for x in [v]+b+d+i+c:x["gate"]=gate;x["horizon_policy"]=policy;x["state_pool"]=e.state_pool
        for q in b:
          rel=di[q["day"]]-di[e.date];q["rel"]=rel
          assert rel<h if q["side"]==1 else rel>=h
        # Notional time-weighted stock exposure based on actual independent daily NAV,
        # use qty vector and fixture close, not realized returns.
        price=fixture[5];days=fixture[0];codes=fixture[1];idx=[codes.index(c0) for c0 in e.picks.split()]
        exposures=[]
        for q in d:
          jj=days.index(q["day"]);qty=np.array([int(x) for x in q["qty"].split()]);exposures.append(float(qty@price[jj,idx]/q["nav"]))
        v["mean_stock_exposure"]=float(np.mean(exposures)) if exposures else 0.;v["exposure_days"]=float(np.sum(exposures));v["fee_total"]=sum(z["fee"] for z in b)
        if policy!="baseline" and h==long:
          assert all(abs(float(v[n])-float(prior_path[key][n]))<1e-8 for n in ("ret","marked_dd","firstseats","orders","cash","exposure_days"));unchanged+=1
        rows.append(v);orders.extend(b);issues.extend(i);checks.extend(c)
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);C=pd.DataFrame(checks);assert (C.max_error<1e-6).all()
 for n,x in [("results",R),("orders",O),("checks",C),("issues",pd.DataFrame(issues)),("skipped",pd.DataFrame(skips)),("matrix_manifest",pd.DataFrame(man))]:x.to_csv(o/(n+".csv"),index=False)
 # Timing distribution diagnostic prior baseline vs fixed authorization.
 O["notional"]=O.qty*O.price;Y=O[O.side==1].groupby(["horizon_policy","gate","capital","scenario","mode","rel"]).agg(fills=("qty","size"),notional=("notional","sum")).reset_index();Y.to_csv(o/"buy_timing.csv",index=False)
 P=[];K=["date","group","gate","capital","scenario","mode","fresh","state_pool"]
 for pol in ("mapped","inverse","fixed_short"):
  a0=R[(R.horizon_policy=="baseline")&R.settled];b=R[(R.horizon_policy==pol)&R.settled]
  q=b.merge(a0,on=K,suffixes=("_new","_base"),validate="one_to_one");q["delta"]=q.ret_new-q.ret_base;q["dd_delta"]=q.marked_dd_new-q.marked_dd_base;q["seats_delta"]=q.firstseats_new-q.firstseats_base;q["exposure_delta"]=q.mean_stock_exposure_new-q.mean_stock_exposure_base;q["horizon_policy"]=pol;q["days_delta"]=q.exposure_days_new-q.exposure_days_base;q["fee_delta"]=q.fee_total_new-q.fee_total_base;q["same_exposure_proxy"]=q.ret_base*q.exposure_days_new/np.maximum(q.exposure_days_base,1e-12);q["matched_delta"]=q.ret_new-q.same_exposure_proxy;P.append(q)
 P=pd.concat(P);P.to_csv(o/"paired.csv",index=False);S=[]
 for pool in ("state","both"):
    q=P[(P.fresh)&(P.group==P.state_pool)] if pool=="state" else P[P.fresh]
    for k,v in q.groupby(["horizon_policy","gate","capital","scenario","mode"]):
     for pe,w in [("all",v),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      if not len(w):continue
      g=w.groupby("date")[["ret_new","ret_base","delta","dd_delta","seats_delta","exposure_delta","days_delta","fee_delta","matched_delta"]].mean();x=g.delta.to_numpy();n=len(x);bl=pd.DataFrame(dict(block=[di[i]//60 for i in g.index],r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));z=bl[ix].sum(1);z=z[:,0]/z[:,1]
      S.append(dict(pool=pool,policy=k[0],gate=k[1],capital=k[2],scenario=k[3],mode=k[4],period=pe,dates=n,base=g.ret_base.mean(),new=g.ret_new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),dd_delta=g.dd_delta.mean(),seats_delta=g.seats_delta.mean(),exposure_delta=g.exposure_delta.mean(),days_delta=g.days_delta.mean(),fee_delta=g.fee_delta.mean(),matched_delta=g.matched_delta.mean()))
 S=pd.DataFrame(S);S.to_csv(o/"paired_summary.csv",index=False)
 out=dict(paths=len(R),settled=int(R.settled.sum()),fills=len(O),issues=len(issues),max_error=float(C.max_error.max()),base_exact=exact,unchanged_exact=unchanged,groups=len(man),state_sha=state_sha);(o/"proof.json").write_text(json.dumps(out,indent=2));print(S[(S.pool=="state")&(S.capital==50000)&(S.scenario=="joint")&(S.period.isin(["all","2024+"]))].round(5).to_string(index=False));print(out)
if __name__=="__main__":main()

