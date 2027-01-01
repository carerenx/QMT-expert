from pathlib import Path
import pandas as pd,numpy as np,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_strategy_response_20270101");Q=pd.read_csv(O/"probability/paths.csv");P=pd.read_csv(O/"response_panel.csv");arms=["ETF","sector_m","sector_r","stock_m","stock_r"]
z=[]
for (g,scope,clock,policy),W in Q.groupby(["group","scope","clock","policy"]):
 for per,T in [("all",W),("early",W[W.end<"2024-01-01"]),("late",W[W.day>="2024-01-01"])]:
  T=T.sort_values("day");n=len(T);C=P[P.group==g].set_index("day").loc[T.day];F=np.zeros((n,6));F[:,0]=C.ETF
  for k,a in enumerate(arms[1:],1):
   f=C[a+"_fraction"].to_numpy();F[:,k]=np.divide(C[a],f,out=np.zeros(n),where=f>0)
  ac=np.array([arms.index(a) if a in arms else 5 for a in T.action]);fr=T.frac.to_numpy();yr=T.day.str[:4].to_numpy();rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"probperm/{g}/{scope}/{clock}/{policy}/{per}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
  for y in np.unique(yr):
   ix=np.flatnonzero(yr==y);p=rng.random((5000,len(ix))).argsort(1);dr+=(F[ix[None,:],ac[ix][p]]*fr[ix][p]).sum(1)/n
  z.append(dict(group=g,scope=scope,clock=clock,policy=policy,period=per,n=n,net=T.net.mean(),random=dr.mean(),pct=(dr<T.net.mean()-1e-12).mean()+.5*(abs(dr-T.net.mean())<=1e-12).mean()))
X=pd.DataFrame(z);X.to_csv(O/"probability/random_control.csv",index=False)
print(X[X.period.eq("late")].groupby(["scope","clock","policy"])[["net","random","pct"]].mean().to_string(float_format=lambda x:f"{100*x:.3f}"))
