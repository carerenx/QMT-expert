from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_industry_20270101")
D=pd.read_csv(O/"decomp_diagnostic.csv");D["period"]=np.where(D.start<"2024-01-01","early","late")
for f in ["raw","neutral"]:
 D[f+"_total"]=D[f+"_m"]-D[f+"_r"];D[f+"_sector"]=D[f+"_m_peer"]-D[f+"_r_peer"];D[f+"_stock"]=D[f+"_total"]-D[f+"_sector"]
D["sector_liq_total"]=D.sector_m-D.sector_r;D["sector_peer_total"]=D.sector_m_industry-D.sector_r_industry
measures=["raw_total","raw_sector","raw_stock","neutral_total","neutral_sector","neutral_stock","sector_liq_total","sector_peer_total"]
rows=[];gr=[]
def con(a,l):
 # a date x target group, l states, group effect then equal average
 r=(l=="R");m=(l=="M")
 return np.divide((a*r).sum(axis=0),r.sum(axis=0),out=np.full(a.shape[1],np.nan),where=r.sum(axis=0)>0)-np.divide((a*m).sum(axis=0),m.sum(axis=0),out=np.full(a.shape[1],np.nan),where=m.sum(axis=0)>0)
for clock,W in D.groupby("schedule"):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  L=Q.pivot(index="start",columns="group",values="state");l=L.to_numpy();n=len(L);yr=np.array([d[:4] for d in L.index])
  rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"attrib/{clock}/{per}".encode()).digest()[:8],"little"))
  idx=((rng.integers(0,n,size=(10000,(n+3)//4))[:,:,None]+np.arange(4))%n).reshape(10000,-1)[:,:n]
  lr=(l[idx]=="R");lm=(l[idx]=="M")
  # permute state rows jointly within year, preserving cross-group vote dependence.
  perms=np.tile(np.arange(n),(5000,1))
  for y in np.unique(yr):
   ix=np.flatnonzero(yr==y);p=rng.random((len(perms),len(ix))).argsort(axis=1);perms[:,ix]=ix[p]
  pr=(l[perms]=="R");pm=(l[perms]=="M")
  for x in measures:
   a=Q.pivot(index="start",columns="group",values=x).reindex(index=L.index,columns=L.columns).to_numpy();assert np.isfinite(a).all()
   eff=con(a,l);effect=eff.mean()
   ar=a[idx];br=np.divide((ar*lr).sum(1),lr.sum(1),out=np.full((len(idx),a.shape[1]),np.nan),where=lr.sum(1)>0);bm=np.divide((ar*lm).sum(1),lm.sum(1),out=np.full((len(idx),a.shape[1]),np.nan),where=lm.sum(1)>0)
   boot=np.nanmean(br-bm,axis=1);ci=np.nanquantile(boot,[.025,.975])
   A=a[None,:,:];z1=np.divide((A*pr).sum(1),pr.sum(1),out=np.full((len(pr),a.shape[1]),np.nan),where=pr.sum(1)>0);z2=np.divide((A*pm).sum(1),pm.sum(1),out=np.full((len(pm),a.shape[1]),np.nan),where=pm.sum(1)>0);dr=np.nanmean(z1-z2,axis=1)
   rows.append(dict(schedule=clock,period=per,metric=x,dates=n,groups=a.shape[1],effect=effect,ci_low=ci[0],ci_high=ci[1],perm_percentile=float((dr<effect).mean()),positive_groups=int((eff>0).sum()),avg_spread_m=float(np.mean([(a[:,j][l[:,j]=="M"]).mean() for j in range(a.shape[1])])),avg_spread_r=float(np.mean([(a[:,j][l[:,j]=="R"]).mean() for j in range(a.shape[1])]))))
   for k,g in enumerate(L.columns):gr.append(dict(schedule=clock,period=per,metric=x,group=g,contrast=eff[k]))
Z=pd.DataFrame(rows);Z.to_csv(O/"attribution_effect.csv",index=False);pd.DataFrame(gr).to_csv(O/"attribution_groups.csv",index=False)
for (clock,period),T in Z.groupby(["schedule","period"]):
 for f in ["raw","neutral"]:
  vals=T.set_index("metric").effect;assert abs(vals[f+"_total"]-vals[f+"_sector"]-vals[f+"_stock"])<1e-10
print(Z[Z.metric.isin(["raw_total","raw_sector","raw_stock","neutral_total","neutral_sector","neutral_stock","sector_peer_total"])].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
X=pd.read_csv(O/"summary.csv");Y=X[X.cost==.006];S=Y.groupby(["schedule","period","policy"],as_index=False).agg(net=("net","mean"),sector_alpha=("sector_alpha","mean"),stock_alpha=("stock_alpha","mean"),trim3_total=("trim3_total","mean"),positive_pools=("net",lambda s:int((s>0).sum())),positive_trim=("trim3_total",lambda s:int((s>0).sum())),cap=("five_full_cap","sum"),invested=("invested","sum"),vs_raw=("vs_raw","mean"))
S.to_csv(O/"policy_aggregate.csv",index=False);print("\nRECENT average across 7 fixed groups\n",S[S.period.eq("late")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
P=pd.read_csv(O/"paths.csv");P["period"]=np.where(P.start<"2024-01-01","early","late");pair=[]
for (clock,g),W in P.groupby(["schedule","group"]):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  T=Q.pivot(index="start",columns="policy",values="gross");N=Q.pivot(index="start",columns="policy",values="n")
  for left,right in [("sector_inverse_resid","sector_inverse_liquid"),("neutral_inverse","raw_inverse"),("neutral_diverse","neutral_inverse")]:
   assert N[left].equals(N[right])
   d=T[left]-T[right];pair.append(dict(schedule=clock,group=g,period=per,left=left,right=right,n=len(d),mean=d.mean(),trim3=np.sort(d)[:-3].mean()))
Pair=pd.DataFrame(pair);Pair.to_csv(O/"paired_replacements.csv",index=False)
print("\nDIRECT SAME-SECTOR stock replacement\n",Pair[(Pair.left=="sector_inverse_resid")&(Pair.period=="all")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
