"""Re-run newly recovered actual-minute stock groups with frozen strategy.
Keep regular vs strict paths separate and unchanged local controls."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("kernel",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--kernel",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_pit_impulse_execution_kernel_20270102"/"strategy.py");a=p.parse_args()
 root=a.root;out=a.out;m=mod(a.kernel)
 T=pd.read_csv(root/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv")
 local=root/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(local/"matrix_manifest.csv");plan=T.merge(M,on=["date","group"],validate="one_to_one")
 G=pd.read_csv(out/"group_coverage.csv");J=pd.read_csv(out/"recovered_manifest.csv");assert len(J)==int(G.recovered.sum())
 F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");cal=F[F.excluded_group==-1].date.tolist();di={d:j for j,d in enumerate(cal)}
 proof=json.loads((root/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));actions={(x["code"],x["ex"]):x for x in proof}
 original=pd.read_csv(root/"dot_historical_constituent_true_5m_execution_20270102"/"summary.csv");original=original[original.policy=="base"]
 rows=[];orders=[];daily=[];issues=[];checks=[]
 for j in J.itertuples():
    ev=next(plan[(plan.date==j.date)&(plan.group==j.group)].itertuples())
    x=m.fixture_from_file(out/j.file,j.sha256)
    for cap in (30000,50000):
      for sc in ("normal","joint"):
        r,o,d,i,c=m.run(x,ev,cap,sc,"base",actions,cal)
        for x0 in [r]+o+d+i+c:x0["gate"]=j.gate
        rows.append(r);orders.extend(o);daily.extend(d);issues.extend(i);checks.extend(c)
 R=pd.DataFrame(rows);O=pd.DataFrame(orders);Q=pd.DataFrame(checks);assert len(R)==len(J)*4
 assert (Q.max_error<1e-6).all() and (Q.min_cash>=-1e-6).all()
 for n,v in [("recovered_results",R),("recovered_orders",O),("recovered_daily",pd.DataFrame(daily)),("recovered_issues",pd.DataFrame(issues)),("recovered_checks",Q)]:v.to_csv(out/(n+".csv"),index=False)
 allpaths=[]
 for gate in ("regular","strict"):
    old=G[(G.gate==gate)&G.old_clean][["date","group"]]
    X=original.merge(old,on=["date","group"],validate="many_to_one");X["gate"]=gate;X["recovered"]=False
    Y=R[R.gate==gate].copy();Y["recovered"]=True
    P=pd.concat([X,Y],ignore_index=True);assert len(P)==int(G[(G.gate==gate)].combined_clean.sum())*4
    allpaths.append(P)
 A=pd.concat(allpaths);A.to_csv(out/"combined_paths.csv",index=False)
 fixed=pd.read_csv(root/"dot_original_pool_exclusion_full_reset_sensitivity_20270102"/"calendar_pairs.csv")
 fixed=fixed[["date","mode","capital","scenario","ret","candidate_ret"]].rename(columns={"ret":"fixed105","candidate_ret":"restored108"})
 pairs=[]
 for gate,V in A[(A.settled)&A.fresh].groupby("gate"):
    K=["date","mode","capital","scenario"]
    x=V.pivot(index=K,columns="group",values="ret").dropna().reset_index()
    x=x.merge(T[["date","state_pool"]].drop_duplicates(),on="date",validate="many_to_one").merge(fixed,on=K,validate="one_to_one")
    x["state"]=np.where(x.state_pool=="hs300",x.hs300,x.zz500);x["equal_two"]=(x.hs300+x.zz500)/2;x["gate"]=gate;pairs.append(x)
 P=pd.concat(pairs);P.to_csv(out/"paired_index.csv",index=False)
 S=[]
 for (gate,cap,sc,mode),g in P.groupby(["gate","capital","scenario","mode"]):
    for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
     if not len(v):continue
     for ctrl in ("fixed105","restored108","equal_two"):
      y=v.state-v[ctrl];z=pd.DataFrame(dict(block=v.date.map(di)//60,y=y)).groupby("block").y.agg(["sum","count"]).to_numpy()
      rng=np.random.default_rng(20270102);ix=rng.integers(0,len(z),(5000,len(z)));q=z[ix].sum(1);b=q[:,0]/q[:,1]
      S.append(dict(gate=gate,capital=cap,scenario=sc,mode=mode,period=pe,control=ctrl,dates=len(v),state_mean=v.state.mean(),control_mean=v[ctrl].mean(),delta=y.mean(),trim3=np.sort(y)[:-3].mean() if len(v)>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 S=pd.DataFrame(S);S.to_csv(out/"paired_summary.csv",index=False);print(R.groupby("gate").agg(paths=("ret","size"),settled=("settled","sum"),orders=("orders","sum")).to_string());print(S[(S.capital==50000)&(S.scenario=="joint")&(S.period=="all")].round(5).to_string(index=False))
 print("recovered paths",len(R),"settled",int(R.settled.sum()),"issues",len(issues),"min_cash",Q.min_cash.min(),"ledger_error",Q.max_error.max())
if __name__=="__main__":main()

