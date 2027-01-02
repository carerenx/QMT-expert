"""Risk-diversified allocation across frozen point-in-time impulse seats.
Offline historical research. No broker API. Uses verified execution kernel.
"""
import argparse,importlib.util,json
from pathlib import Path
import numpy as np,pandas as pd
def module(path):
 s=importlib.util.spec_from_file_location("weighted_exec",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def bounded(w):
    # Euclidean projection onto sum=1, .10<=w_i<=.30; fixed constraints,
    # never choose caps from historical results.
    lo=-1.;hi=1.
    for _ in range(80):
        x=(lo+hi)/2;v=np.clip(w-x,.10,.30)
        if v.sum()>1:lo=x
        else:hi=x
    v=np.clip(w-(lo+hi)/2,.10,.30);assert abs(v.sum()-1)<1e-10
    return v
def risk_weights(returns):
    n=returns.shape[1];eq=np.ones(n)/n
    if returns.shape!=(60,5) or not np.isfinite(returns).all():return eq,eq,"insufficient"
    c=np.cov(returns,rowvar=False);v=np.diag(c)
    if (v<=1e-12).any():return eq,eq,"degenerate"
    c=.5*c+.5*np.diag(v)
    if np.linalg.eigvalsh(c).min()<=0:return eq,eq,"singular"
    inv=1/np.sqrt(v);inv/=inv.sum()
    x=1/np.sqrt(v)
    # Coordinate descent solve equal risk budget on shrunk covariance.
    for _ in range(100):
        old=x.copy()
        for i in range(n):
            aa=c[i,i];b=c[i]@x-aa*x[i]
            x[i]=(-b+np.sqrt(b*b+4*aa/n))/(2*aa)
        if np.max(abs(x-old)/np.maximum(old,1e-8))<1e-9:break
    w=x/x.sum();rc=w*(c@w);assert np.max(abs(rc/rc.sum()-1/n))<1e-5
    return bounded(inv),bounded(w),"valid"
def self_test():
    rng=np.random.default_rng(24);r=rng.normal(0,[.01,.02,.03,.04,.05],(60,5))
    inv,erc,s=risk_weights(r)
    assert s=="valid" and np.isclose(inv.sum(),1) and np.isclose(erc.sum(),1)
    assert (inv>=.10-1e-12).all() and (inv<=.30+1e-12).all()
    assert (erc>=.10-1e-12).all() and (erc<=.30+1e-12).all()
    assert np.allclose(risk_weights(r[:40])[0],np.ones(5)/5)
    print("SELF_TEST passed",flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 a.out.mkdir(parents=True,exist_ok=True);self_test()
 root=a.root;m=module(Path(__file__).parent/"weighted_executor.py")
 targets=root/"dot_historical_constituent_true_5m_source_20270102";src=root/"dot_historical_constituent_true_5m_audit_20270102"
 T=pd.read_csv(targets/"frozen_targets.csv");M=pd.read_csv(src/"matrix_manifest.csv");plans=T.merge(M,on=["date","group"],validate="one_to_one")
 A=np.load(root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={c:i for i,c in enumerate(C)}
 close=A["close"];ref=A["preclose"];tr=A["trade"]
 F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");calendar=F[F.excluded_group==-1].date.tolist()
 proof=json.loads((root/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));action={(x["code"],x["ex"]):x for x in proof}
 rows=[];orders=[];daily=[];checks=[];issues=[];weights=[]
 eq=np.ones(5)/5
 for ev in plans.itertuples():
    if not ev.clean:continue
    j=di[ev.date];names=[("sh." if c.startswith("6") else "sz.")+c for c in ev.picks.split()];ix=[ci[c] for c in names]
    q=close[max(0,j-60):j,ix];r=ref[max(0,j-60):j,ix];t=tr[max(0,j-60):j,ix]
    with np.errstate(invalid="ignore",divide="ignore"):
        valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((t==1)|((t==0)&(abs(q/r-1)<1e-7)))
        rr=np.where(valid,np.log(q.astype(float)/r.astype(float)),np.nan)
    iw,ew,status=risk_weights(rr)
    fixture=m.fixture_from_file(src/"matrices"/ev.file,ev.sha)
    for arm,w in (("equal",eq),("inverse_vol",iw),("bounded_erc",ew)):
        for i,c in enumerate(names):weights.append(dict(date=ev.date,group=ev.group,mode=ev.mode,arm=arm,code=c,weight=w[i],status=status))
        for cap in (20000,30000,50000):
         for sc in ("normal","joint"):
          result,oo,dd,ii,cc=m.run(fixture,ev,cap,sc,"base",action,calendar,weights=w)
          for z in [result]+oo+dd+ii+cc:z["arm"]=arm;z["weight_status"]=status
          rows.append(result);orders.extend(oo);daily.extend(dd);issues.extend(ii);checks.extend(cc)
 P=pd.DataFrame(rows);O=pd.DataFrame(orders);Q=pd.DataFrame(checks);W=pd.DataFrame(weights)
 for name,v in [("summary",P),("orders",O),("daily",pd.DataFrame(daily)),("checks",Q),("issues",pd.DataFrame(issues)),("weights",W)]:v.to_csv(a.out/(name+".csv"),index=False)
 assert (Q.max_error<1e-6).all() and (Q.min_cash>=-1e-6).all()
 # For fixed prior equal weighting verify all 3w/5w base paths remain exact.
 orig=pd.read_csv(root/"dot_historical_constituent_true_5m_execution_20270102"/"summary.csv")
 key=["date","mode","group","capital","scenario"]
 base=P[(P.arm=="equal")&(P.capital.isin([30000,50000]))]
 J=base.merge(orig[orig.policy=="base"],on=key,suffixes=("_new","_old"),validate="one_to_one")
 assert len(J)==len(base)==len(orig[orig.policy=="base"])
 for f in ["ret","marked_dd","cash","firstseats","orders"]:assert np.allclose(J[f+"_new"],J[f+"_old"],atol=1e-8,rtol=1e-10)
 results=[];pair=[]
 K=["date","mode","group","capital","scenario","fresh","weight_status"]
 X=P[P.settled].pivot(index=K,columns="arm",values="ret").dropna().reset_index()
 for arm in ("inverse_vol","bounded_erc"):
    Z=X.copy();Z["delta"]=Z[arm]-Z.equal;Z["arm"]=arm;pair.append(Z)
 Y=pd.concat(pair);Y.to_csv(a.out/"paired.csv",index=False)
 # Correlated pools collapse to one date before interval calculation.
 for (cap,sc,arm,mode),g in Y.groupby(["capital","scenario","arm","mode"]):
    for pe,v in [("all",g),("fresh",g[g.fresh]),("fresh_valid",g[g.fresh&(g.weight_status=="valid")]),("2024+",g[g.date>="2024-01-01"])]:
     if not len(v):continue
     z=v.groupby("date").delta.mean().sort_index();n=len(z);x=z.to_numpy();rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=x[ix].mean(1)
     results.append(dict(capital=cap,scenario=sc,arm=arm,mode=mode,period=pe,groups=len(v),dates=n,delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 S=pd.DataFrame(results);S.to_csv(a.out/"paired_summary.csv",index=False);print(S[(S.capital==50000)&(S.scenario=="joint")].round(5).to_string(index=False))
 print("paths",len(P),"settled",int(P.settled.sum()),"orders",len(O),"baseline match",len(J),"issues",len(issues),"weight groups",W.groupby(["date","group"]).status.first().value_counts().to_dict(),flush=True)
if __name__=="__main__":main()

