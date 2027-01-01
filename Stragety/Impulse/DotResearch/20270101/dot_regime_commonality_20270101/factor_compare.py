from pathlib import Path
import pandas as pd,numpy as np,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_commonality_20270101")
B=pd.read_csv(O/"daily_states.csv");A=pd.read_csv(O/"equal_factor/daily_states.csv");G=pd.read_csv(O/"group_sync/daily_states.csv")
B=B[B.day>="2021-01-06"].copy();assert len(B)==len(A)==len(G)==9401
key=["group","day","end","i"]
m=B[key+["state","regime","future_r2","future_disp"]].rename(columns={"state":"ETF_state","regime":"ETF_regime","future_r2":"ETF_r2","future_disp":"ETF_disp"})
m=m.merge(A[key+["state","regime","future_r2","future_disp"]].rename(columns={"state":"EW_state","regime":"EW_regime","future_r2":"EW_r2","future_disp":"EW_disp"}),on=key,validate="one_to_one")
m=m.merge(G[key+["state","regime","future_r2","future_disp"]].rename(columns={"state":"SYNC_state","regime":"SYNC_regime","future_r2":"SYNC_r2","future_disp":"SYNC_disp"}),on=key,validate="one_to_one")
assert np.allclose(m.EW_r2,m.SYNC_r2) and np.allclose(m.EW_disp,m.SYNC_disp)
m.to_csv(O/"factor_comparison_daily.csv",index=False)
out=[]
for per,W in [("all",m),("early",m[m.end<"2024-01-01"]),("late",m[m.day>="2024-01-01"])]:
 days=sorted(W.day.unique());groups=sorted(W.group.unique());n=len(days)
 rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"same_labels/{per}".encode()).digest()[:8],"little"));starts=rng.integers(0,n,size=(10000,(n+19)//20));rem=n%20
 def bsum(a,k):return sum(np.roll(a,-j,axis=0) for j in range(k))
 def draw(a):return bsum(a,20)[starts[:,:-1]].sum(1)+bsum(a,rem)[starts[:,-1]] if rem else bsum(a,20)[starts].sum(1)
 def piv(v):return W.assign(val=v).pivot(index="day",columns="group",values="val").reindex(index=days,columns=groups).to_numpy()
 for cls in ["ETF","EW","SYNC"]:
  label=W[cls+"_regime"]
  for metric in ["ETF_r2","EW_r2","ETF_disp","EW_disp"]:
   if metric.endswith("_r2"):x=label=="systemic";y=label=="structural"
   else:x=label=="structural";y=label=="systemic"
   a=piv(W[metric]);b=piv(x.astype(float));c=piv(y.astype(float));r=(a*b).sum(0)/b.sum(0);s=(a*c).sum(0)/c.sum(0);d=r-s
   n1=draw(b);n2=draw(c);u=np.divide(draw(a*b),n1,out=np.full_like(n1,np.nan),where=n1>0);v=np.divide(draw(a*c),n2,out=np.full_like(n2,np.nan),where=n2>0);ci=np.quantile(np.nanmean(u-v,axis=1),[.025,.975])
   out.append(dict(period=per,classifier=cls,label=metric,first=r.mean(),second=s.mean(),delta=d.mean(),ci_low=ci[0],ci_high=ci[1],groups_positive=int((d>0).sum()),dates=n))
R=pd.DataFrame(out);R.to_csv(O/"factor_comparison_effect.csv",index=False)
print(R.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print("Agreement",[(p,float((m.ETF_regime==m[p+"_regime"]).mean())) for p in ["EW","SYNC"]])
