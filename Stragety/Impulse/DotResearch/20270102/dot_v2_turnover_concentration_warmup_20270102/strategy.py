"""Prior-close turnover concentration transfer to frozen pulse execution."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 f=o/"concentration_extended.csv";Q=pd.read_csv(f);Q["prior_state"]=Q.groupby("omit").state.shift(1);Q["prior_date"]=Q.groupby("omit").date.shift(1)
 Z=Q.pivot(index="date",columns="omit",values="prior_state");D=Q[Q.omit==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 A=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");B=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv");F=pd.concat([A[["date","mode","state_pool"]].drop_duplicates().assign(family="stock"),B[B.hold>0][["date","mode"]].assign(family="ETF")],ignore_index=True).merge(Z.rename(columns={-1:"state",0:"omit0",1:"omit1",2:"omit2",3:"omit3",4:"omit4"}),left_on="date",right_index=True,how="left",validate="many_to_one")
 old=pd.read_csv(r/"dot_v2_turnover_concentration_state_20270102"/"concentration.csv");old=old[old.omit==-1].set_index("date").state.shift(1);F["restored"]=F.date.map(old).eq("unknown");F["mapped"]=np.where(F.state=="high","large",np.where(F.state=="low","mid","unknown"));F["prior_date"]=F.date.map(Q[Q.omit==-1].set_index("date").prior_date);assert (F.prior_date<F.date).all();F["cohort_equal"]=sum((F["omit"+str(i)]==F.state).astype(int) for i in range(5))
 F.to_csv(o/"frozen.csv",index=False);h=sha(o/"frozen.csv");(o/"freeze.json").write_text(json.dumps(dict(source_sha=sha(f),freeze_sha=h,events=len(F)),indent=2))
 # Actual historical outcome file opened after freeze.
 P=pd.read_csv(r/"dot_v2_recovered_official_status_20270102"/"combined_paths.csv");P=P[P.fresh&P.settled&(P.policy=="base")].copy();P["family"]="stock";P["instrument"]=P.group.map({"hs300":"large","zz500":"mid"})
 X=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"paths.csv",dtype={"code":str});X=X[X.settled].copy();X["family"]="ETF";X["instrument"]=X.code.map({"510300":"large","510500":"mid"});X["gate"]="actual";X["scenario"]=np.where(X.pressure,"joint","normal")
 K=["date","family","mode","capital","scenario","gate"];W=pd.concat([P,X])[K+["instrument","ret"]].pivot(index=K,columns="instrument",values="ret").reset_index();W=W.merge(F,on=["date","family","mode"],validate="many_to_one");W["matched"]=W[["large","mid"]].notna().all(axis=1);W.to_csv(o/"coverage.csv",index=False)
 T=W[W.matched&(W.mapped!="unknown")].copy();T["choice"]=np.where(T.mapped=="large",T.large,T.mid);T["reverse"]=np.where(T.mapped=="large",T.mid,T.large);T["equal"]=.5*(T.large+T.mid);T["original"]=np.where(T.state_pool=="hs300",T.large,np.where(T.state_pool=="zz500",T.mid,np.nan))
 T.to_csv(o/"paired.csv",index=False);S=[]
 for k,v in T.groupby(K[1:]):
  for period,w in [("all",v),("2024+",v[v.date>="2024-01-01"]),("restored_2020",v[v.restored]),("old_known",v[~v.restored])]:
   for control in ["large","mid","reverse","equal","original"]:
    g=w[w[control].notna()];x=(g.choice-g[control]).to_numpy();n=len(x)
    if not n:continue
    z=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);b=z[rng.integers(0,len(z),(10000,len(z)))].sum(1);b=b[:,0]/b[:,1]
    S.append(dict(**dict(zip(K[1:],k)),period=period,control=control,dates=n,large_choices=int((g.mapped=="large").sum()),base=g[control].mean(),mapped=g.choice.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975),stable=int((g.cohort_equal==5).sum())))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(freeze_sha=h,events=len(F),matched_paths=len(T),distinct_matched=T.groupby("family").date.nunique().to_dict(),all_matched_settled=True);(o/"transfer_proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")&(S.period=="all")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()



