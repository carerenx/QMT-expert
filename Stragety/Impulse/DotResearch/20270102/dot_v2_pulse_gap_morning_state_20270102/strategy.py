"""Predeclared pulse composition: overnight gap vs observed first 30 minutes."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p):
 s=importlib.util.spec_from_file_location("etf",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def classify(j,code,mode,D,cl,bars,ac,qual):
 q=bars[code][j];cash,split,_=ac[code].get(D[j],(0.,1.,None));ref=(cl[code].iloc[j-1]-cash)/split
 first=q[0];last=q[5];sign=1 if mode=="jump" else -1
 if not qual[code][j] or not np.isfinite(first).all() or not np.isfinite(last).all() or min(first[0],last[3],ref)<=0:return np.nan,np.nan,"unknown"
 gap=sign*np.log(first[0]/ref);morning=sign*np.log(last[3]/first[0])
 return gap,morning,("g+" if gap>0 else "g-")+("m+" if morning>0 else "m-")
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 m=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,ac,q,audit=m.load(r);D=cl.index.tolist();di={d:j for j,d in enumerate(D)}
 T=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv");T=T[T.group==T.state_pool].copy()
 E=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",dtype={"trigger":str});E=E[E.hold>0]
 N=pd.read_csv(r/"dot_v2_novel_mid_jump_affordable_20270102"/"event_freeze.csv",dtype={"trigger":str})
 z=[]
 for label,w in [("original_stock",T),("isolated_etf",E),("novel_stock",N)]:
  for e in w.itertuples():
   c=("510300" if e.group=="hs300" else "510500") if label=="original_stock" else e.trigger;j=di[e.date];gap,mo,st=classify(j,c,e.mode,D,cl,bars,ac,q)
   # Prefix invariance: no dependence on the current daily close or any subsequent values.
   tmp=cl.iloc[:j+1].copy();tmp.iloc[-1]*=1.123;v=classify(j,c,e.mode,D[:j+1],tmp,{c:bars[c][:j+1]},ac,{c:q[c][:j+1]});assert st==v[2] and np.allclose([gap,mo],v[:2],equal_nan=True)
   z.append(dict(family=label,date=e.date,mode=e.mode,index=c,gap=gap,morning=mo,state=st,confirm=st.endswith("m+")))
 F=pd.DataFrame(z).drop_duplicates(["family","date"]);F.to_csv(o/"frozen_states.csv",index=False);h=sha(o/"frozen_states.csv");(o/"freeze.json").write_text(json.dumps(dict(sha=h,rows=len(F),prefix=True),indent=2))
 # Outcomes are opened only after deterministic state construction.
 P=pd.read_csv(r/"dot_v2_recovered_official_status_20270102"/"combined_paths.csv");P=P[P.fresh&P.settled&(P.policy=="base")].merge(T[["date","group"]],on=["date","group"],validate="many_to_one");P["family"]="original_stock";P["instrument"]=P.group
 X=pd.read_csv(r/"dot_v2_isolated_index_pulse_state_20270102"/"paths.csv",dtype={"code":str,"trigger":str});X=X[X.settled];X["family"]="isolated_etf";X["instrument"]=X.code;X["gate"]="actual";X["scenario"]=np.where(X.pressure,"joint","normal");X["marked_dd"]=X.dd
 Y=pd.read_csv(r/"dot_v2_novel_mid_jump_affordable_20270102"/"results.csv");Y=Y[Y.settled&(Y.arm=="baseline")];Y["family"]="novel_stock";Y["instrument"]=Y.group
 R=pd.concat([P,X,Y],ignore_index=True)[["family","date","mode","instrument","gate","capital","scenario","ret","marked_dd"]].merge(F,on=["family","date","mode"],validate="many_to_one");R=R[R.state!="unknown"];R["confirm_ret"]=np.where(R.confirm,R.ret,0.);R["delta"]=R.confirm_ret-R.ret
 K=["family","instrument","mode","gate","capital","scenario"];S=[];A=[]
 for k,w in R.groupby(K):
  for period,v in [("all",w),("2024+",w[w.date>="2024-01-01"])]:
   if not len(v):continue
   for label,g in [("all",v),("morning_confirm",v[v.confirm]),("morning_against",v[~v.confirm])]+list(v.groupby("state")):
    if not len(g):continue
    x=g.ret.to_numpy();n=len(x);S.append(dict(**dict(zip(K,k)),period=period,state=label,n=n,mean=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,dd=g.marked_dd.mean()))
   x=v.delta.to_numpy();n=len(x);b=pd.DataFrame(dict(block=[di[j]//60 for j in v.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=b[rng.integers(0,len(b),(10000,len(b)))].sum(1);z=z[:,0]/z[:,1]
   count=int(v.confirm.sum());random_gain=count/n*v.ret.mean();A.append(dict(**dict(zip(K,k)),period=period,n=n,entered=count,base=v.ret.mean(),filtered=v.confirm_ret.mean(),same_active=random_gain,delta=x.mean(),active_excess=v.confirm_ret.mean()-random_gain,trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 R[["family","date","instrument","mode","gate","capital","scenario","gap","morning","state","confirm","ret","confirm_ret","delta","marked_dd"]].to_csv(o/"paired.csv",index=False);pd.DataFrame(S).to_csv(o/"state_summary.csv",index=False);B=pd.DataFrame(A);B.to_csv(o/"filter_summary.csv",index=False)
 proof=dict(freeze_sha=h,events=len(F),paths=len(R),prefix=True,all_settled=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(B[(B.scenario=="joint")&(B.capital==30000)&(B.period=="all")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


