"""Study551: retrospective outcome-blind OI state matching; no trade selection."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def linear_sum_assignment(C):
 # Hungarian primal-dual rectangular min-cost assignment, rows<=columns.
 a=np.asarray(C,float);n,m=a.shape;assert n<=m
 u=np.zeros(n+1);v=np.zeros(m+1);p=np.zeros(m+1,dtype=int);way=np.zeros(m+1,dtype=int)
 for i in range(1,n+1):
  p[0]=i;j0=0;minv=np.full(m+1,np.inf);used=np.zeros(m+1,dtype=bool)
  while True:
   used[j0]=True;i0=p[j0];delta=np.inf;j1=0
   for j in range(1,m+1):
    if used[j]:continue
    cur=a[i0-1,j-1]-u[i0]-v[j]
    if cur<minv[j]:minv[j]=cur;way[j]=j0
    if minv[j]<delta:delta=minv[j];j1=j
   assert np.isfinite(delta)
   for j in range(m+1):
    if used[j]:u[p[j]]+=delta;v[j]-=delta
    else:minv[j]-=delta
   j0=j1
   if p[j0]==0:break
  while True:
   j1=way[j0];p[j0]=p[j1];j0=j1
   if j0==0:break
 jj=np.zeros(n,dtype=int)
 for j in range(1,m+1):
  if p[j]>0:jj[p[j]-1]=j-1
 assert len(set(jj))==n
 return np.arange(n),jj
# Small exhaustive assignment verification independent of research data.
from itertools import permutations
for A0 in (np.array([[3,1,2],[2,3,1]]),np.array([[1000,100,100],[1000,100,100]]),np.array([[4,2,3,9],[2,8,3,1],[5,0,4,7]])):
 i0,j0=linear_sum_assignment(A0);assert abs(A0[i0,j0].sum()-min(sum(A0[k,j] for k,j in enumerate(perm)) for perm in permutations(range(A0.shape[1]),A0.shape[0])))<1e-9

def matching(g):
 # Greedy chronology is avoided; maximize valid pairs then minimize predeclared covariate distance.
 H=g[g.high].reset_index(drop=True);L=g[~g.high].reset_index(drop=True)
 if not len(H) or not len(L):return []
 dy=np.abs(H.date.str[:4].astype(int).to_numpy()[:,None]-L.date.str[:4].astype(int).to_numpy()[None,:])
 dv=np.abs(np.log(H.prior_ewma.to_numpy())[:,None]-np.log(L.prior_ewma.to_numpy())[None,:])
 dday=np.abs(H.days_to_nominal.to_numpy()[:,None]-L.days_to_nominal.to_numpy()[None,:])
 dt=np.abs(H.prior20_ret.to_numpy()[:,None]-L.prior20_ret.to_numpy()[None,:])
 same_sign=(H.prior20_ret.to_numpy()[:,None]>0)==(L.prior20_ret.to_numpy()[None,:]>0)
 valid=(dy<=1)&(dv<=.20)&(dday<=1)&same_sign&(dt<=.10)
 # Each high row has own no-match column cost 100; prohibited match > no match.
 cost=np.where(valid,dv/.20+dt/.10+dday/1+dy/1,1000.)
 C=np.c_[cost,np.ones((len(H),len(H)))*100]
 ii,jj=linear_sum_assignment(C);rows=[]
 for i,j in zip(ii,jj):
  if j>=len(L):continue
  assert valid[i,j];a,b=H.iloc[i],L.iloc[j]
  rows.append(dict(product=a["product"],high_date=a.date,low_date=b.date,log_prior_vol_distance=dv[i,j],prior20_distance=dt[i,j],expiry_distance=dday[i,j],year_distance=dy[i,j],risk_delta=np.log(a.relative_risk)-np.log(b.relative_risk),realized_delta=np.log(a.realized3)-np.log(b.realized3),abs_delta=a.abs_return-b.abs_return,ret_delta=a.forward_return-b.forward_return,high_risk=a.relative_risk,low_risk=b.relative_risk))
 return rows
def compare(v):
 v=np.array(v,float);n=len(v)
 if n<3:return dict(n=n,mean=float(v.mean()) if n else np.nan,lo=np.nan,hi=np.nan,trim=np.nan,sign_p=np.nan)
 rng=np.random.default_rng(20270102);x=v[rng.integers(0,n,(10000,n))].mean(1);sign=rng.choice((-1,1),(10000,n));z=(sign*v).mean(1)
 # For lower risk hypothesis, remove three most favorable (most negative) matched effects.
 return dict(n=n,mean=v.mean(),lo=np.quantile(x,.025),hi=np.quantile(x,.975),trim=np.sort(v)[min(3,n-1):].mean(),sign_p=(1+np.sum(z<=v.mean()))/(1+len(z)))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();q=a.root/"dot_v2_expiry_oi_concentration_state_20270102"/"events_local.csv";E=pd.read_csv(q)
 R=[];S=[];C=[]
 for prod,g in E.groupby("product"):
  for win,d in [("all",g),("early",g[g.date<"2024-01-01"]),("late",g[g.date>="2024-01-01"])]:
   rr=matching(d)
   for row in rr:row["window"]=win;R.append(row)
   x=pd.DataFrame(rr)
   C.append(dict(product=prod,window=win,high=int(d.high.sum()),low=int((~d.high).sum()),matches=len(rr)))
   for col in ("risk_delta","realized_delta","abs_delta","ret_delta"):
    S.append(dict(product=prod,window=win,metric=col,**compare(x[col] if len(x) else [])))
 # Source state groups immutable; verify matching does not depend on future outcomes.
 u=E.copy()
 for c in ("relative_risk","realized3","abs_return","forward_return"):u[c]=u[c]*10+.01
 for prod,g in E.groupby("product"):
  a0=matching(g);b0=matching(u[u["product"]==prod])
  assert [(x["high_date"],x["low_date"]) for x in a0]==[(x["high_date"],x["low_date"]) for x in b0]
 T=pd.DataFrame(S);T.to_csv(a.out/"summary.csv",index=False);pd.DataFrame(R).to_csv(a.out/"matched.csv",index=False);C=pd.DataFrame(C);C.to_csv(a.out/"coverage.csv",index=False)
 proof=dict(events=len(E),match_rows=len(R),source_sha=hashlib.sha256(q.read_bytes()).hexdigest(),outcome_mutation_match_exact=True,retrospective_match_not_trade=True);(a.out/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(C.to_string(index=False));print(T.round(5).to_string(index=False))
if __name__=="__main__":main()
