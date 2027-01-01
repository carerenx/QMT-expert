from pathlib import Path
import hashlib,json
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse")
O=R/"dot_jump_new_sample_20270101";P=R/"dot_jump_entry_20270101"
f=pd.read_csv(P/"features_frozen.csv");f=f[(f.group=="original")&(f["sample"]=="main")].sort_values("day")
q=pd.read_csv(P/"exploratory_strength_signals.csv");q=q[(q.rule=="strength")&(q["sample"]=="main")].set_index("start")
dates=f.day.tolist();assert len(dates)==36
F={"strength":q.loc[dates,"keep"].to_numpy(bool),"low_volume":~f.volume.to_numpy(bool)}
raw=pd.read_csv(P/"opportunities.csv");raw=raw[(raw.rule=="volume")&(raw["sample"]=="main")]
years=np.array([int(x[:4]) for x in dates]);rng=np.random.default_rng(20270101)
N=10000;n=len(dates);blocks=rng.integers(0,n,size=(N,9))
boot=(blocks[:,:,None]+np.arange(4)[None,None,:])%n;boot=boot.reshape(N,n)
groups=["original","external","equal6"];six=["E","F","C","D","V84","peer72"]
out=[];yrows=[]
for hyp,flags in F.items():
 # same date selection across all portfolio comparisons; preserves exact calendar-year count
 mask=np.zeros((N,n),bool)
 for year in sorted(set(years)):
  ix=np.flatnonzero(years==year);count=int(flags[ix].sum())
  for i in range(N):mask[i,rng.choice(ix,count,replace=False)]=True
 for pr in ["strict","half"]:
  m=raw[raw.pressure==pr].pivot(index="start",columns="group",values="base").loc[dates]
  for g in groups:
   ret=m[six].mean(axis=1).to_numpy() if g=="equal6" else m[g].to_numpy()
   delta=ret*flags-ret;mean=delta.mean();sim=delta[boot].mean(axis=1)
   placebo=(mask*ret).mean(axis=1);actual=(ret*flags).mean()
   pc=float((placebo<actual-1e-12).mean()+.5*(abs(placebo-actual)<=1e-12).mean())
   leave=[]
   for y in sorted(set(years)):
    ix=years==y;d=delta[~ix].mean();leave.append(d)
    yrows.append(dict(hypothesis=hyp,group=g,pressure=pr,year=int(y),n=int(ix.sum()),kept=int(flags[ix].sum()),base=ret[ix].mean(),net=(ret*flags)[ix].mean(),delta=delta[ix].mean(),leave_year_out=d))
   out.append(dict(hypothesis=hyp,group=g,pressure=pr,n=n,kept=int(flags.sum()),net=actual,base=ret.mean(),delta=mean,boot_low=np.quantile(sim,.025),boot_high=np.quantile(sim,.975),boot_positive=float((sim>0).mean()),matched_year_random_mean=placebo.mean(),year_random_percentile=pc,leave_year_min=min(leave),leave_year_max=max(leave),trim3=np.sort(delta)[:-3].mean()))
S=pd.DataFrame(out);Y=pd.DataFrame(yrows);S.to_csv(O/"concentration_audit.csv",index=False);Y.to_csv(O/"concentration_by_year.csv",index=False)
print(S.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print(Y[(Y.group=="original")&(Y.pressure=="strict")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)

