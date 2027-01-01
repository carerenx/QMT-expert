from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_style_20270101")
S=pd.read_csv(O/"states.csv");S["breadth_delta"]=S.breadth.diff()
S["transition"]=np.where(S.breadth_delta>=.1,np.where(S.etf_r20>0,"expansion","repair"),np.where(S.breadth_delta<=-.1,np.where(S.etf_r20>0,"divergence","deterioration"),np.where(S.etf_r20>0,"stable_up","stable_down")))
S=S[S.payoff!="W"].copy();assert S.breadth_delta.notna().all()
S["period"]=np.where(S.start<"2024-01-01","early","late")
S["direction"]=np.where(S.transition=="expansion","M",np.where(S.transition=="repair","R","C"))
S.to_csv(O/"transition_states.csv",index=False)
B=pd.read_csv(O/"evaluation_paths.csv").merge(S[["j","transition","breadth_delta","direction"]],on="j",validate="many_to_one")
out=[];pol=[]
for g,W in [("ETF",S)]+list(B.groupby("group")):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  Q=Q.sort_values("j");n=len(Q)
  for state,x in Q.groupby("transition"):
   row=dict(group=g,period=per,state=state,n=len(x),etf_net=(x.etf_fwd-.002).mean())
   if g!="ETF":row.update(whole=(x.whole-.006).mean(),momentum=(x.momentum-.006).mean(),reversal=(x.reversal-.006).mean(),spread=(x.momentum-x.reversal).mean(),mom_alpha=(x.momentum-x.whole).mean(),rev_alpha=(x.reversal-x.whole).mean())
   out.append(row)
  on=Q.direction.to_numpy()!="C";m=Q.etf_fwd.to_numpy()-.002 if g=="ETF" else Q.momentum.to_numpy()-.006;r=m if g=="ETF" else Q.reversal.to_numpy()-.006
  w=m if g=="ETF" else Q.whole.to_numpy()-.006
  ch=Q.direction.to_numpy();act=np.where(ch=="M",m,np.where(ch=="R",r,0));d=act-w*on
  rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"transition/{g}/{per}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
  year=Q.start.str[:4].to_numpy()
  for y in np.unique(year):
   ix=np.flatnonzero(year==y)
   for j in range(len(dr)):
    c=rng.permutation(ch[ix]);dr[j]+=np.where(c=="M",m[ix],np.where(c=="R",r[ix],0)).sum()/n
  cap=None if g=="ETF" else int(((np.where(ch=="M",Q.mom_cap,np.where(ch=="R",Q.rev_cap,0))==5)&on).sum())
  v=np.r_[1,np.cumprod(1+act)]
  pol.append(dict(group=g,period=per,n=n,invested=int(on.sum()),expansion=int((ch=="M").sum()),repair=int((ch=="R").sum()),net=act.mean(),conditional=act[on].mean() if on.any() else None,vs_whole=d.mean(),trim3=np.sort(d)[:-3].mean(),vs_fixed_m=(act-m*on).mean(),vs_fixed_r=(act-r*on).mean(),random=dr.mean(),percentile=(dr<act.mean()-1e-12).mean()+.5*(abs(dr-act.mean())<=1e-12).mean(),compound=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min(),cap=cap))
A=pd.DataFrame(out);P=pd.DataFrame(pol);A.to_csv(O/"transition_conditioned.csv",index=False);P.to_csv(O/"transition_policy.csv",index=False)
print(A[(A.group=="ETF")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print(P[P.period=="all"].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
