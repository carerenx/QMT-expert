from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_transition_20270101")
S=pd.read_csv(O/"daily_states.csv");C=pd.read_csv(O/"daily_candidates.csv");A=json.loads((O/"audit.json").read_text())
assert A["previous_state_matches"]==1785 and A["previous_basket_matches"]>1000
start=A["first"];S=S[S.day>=start].copy();assert len(S)*2==len(C)
C=C.set_index(["group","day","direction"]);assert C.index.is_unique
methods=["repeat","first","flip","confirm","breadth_first","sector_first"]
events=[];all_daily=[];skips=[]
for g,W in S.groupby("group"):
 W=W.sort_values("i");assert W.i.is_monotonic_increasing and (W.i.diff().dropna()==1).all()
 for x in W.itertuples():
  if x.state in ["M","R"]:
   d=-1 if x.state=="M" else 1;a=C.loc[(g,x.day,d)]
   all_daily.append(dict(group=g,day=x.day,end=x.end,state=x.state,age=x.age,i=x.i,wide=a.wide,wide_alpha=a.wide_alpha,basket=a.basket,basket_alpha=a.basket_alpha))
 for method in methods:
  free=-1
  for x in W.itertuples():
   if method in ["repeat","first","flip","confirm"]:
    trigger=x.state!="C" if method=="repeat" else bool(getattr(x,method))
    label=x.state;d=-1 if label=="M" else 1 if label=="R" else 0
   elif method=="breadth_first":
    trigger=bool(x.breadth_first);label=x.breadth_state;d=1 if label=="expansion" else -1 if label=="repair" else 0
   else:
    trigger=bool(x.sector_first);label=x.sector_state;d=-1 if label=="M" else 1 if label=="R" else 0
   if not trigger or d==0:continue
   if x.i<free:
    skips.append(dict(group=g,method=method,day=x.day,available_i=free,trigger_state=label));continue
   free=x.i+10;row=C.loc[(g,x.day,d)];opp=C.loc[(g,x.day,-d)]
   sm=C.loc[(g,x.day,1)];sr=C.loc[(g,x.day,-1)]
   # theoretical equal-sector price bench is normalized to selected fraction, typically all 5
   def scaled(v,frac,target):return float(v/frac*target) if frac>0 else np.nan
   events.append(dict(group=g,method=method,day=x.day,end=x.end,i=x.i,state=label,style=x.state,direction=d,age=x.age,breadth=x.breadth,breadth_delta=x.breadth_delta,wide=row.wide,wide_fraction=row.wide_fraction,wide_alpha=row.wide_alpha,wide_etf=row.wide_etf,wide_vs_strong=row.wide-scaled(sm.wide,sm.wide_fraction,row.wide_fraction),wide_vs_weak=row.wide-scaled(sr.wide,sr.wide_fraction,row.wide_fraction),wide_vs_opp=row.wide-scaled(opp.wide,opp.wide_fraction,row.wide_fraction),basket=row.basket,fraction=row.fraction,basket_alpha=row.basket_alpha,basket_etf=row.basket_etf,basket_vs_opp=row.basket-scaled(opp.basket,opp.fraction,row.fraction),selected=row.selected,cap=row.cap,complete_cap=row.complete_cap,corp=row.corp,codes=row.codes,sectors=row.sectors,wide_sectors=row.wide_sectors))
E=pd.DataFrame(events);E.to_csv(O/"events.csv",index=False);pd.DataFrame(skips).to_csv(O/"blocked_triggers.csv",index=False);D=pd.DataFrame(all_daily);D.to_csv(O/"age_paths.csv",index=False)
assert E.groupby(["group","method"]).i.apply(lambda x:(x.diff().dropna()>=10).all()).all()
periods=["all","early","late"];results=[]
for g,W in S.groupby("group"):
 W=W.sort_values("i").copy()
 for method in methods:
  F=E[(E.group==g)&(E.method==method)].copy()
  col="state" if method in ["repeat","first","flip","confirm"] else "breadth_state" if method=="breadth_first" else "sector_state"
  for per in periods:
   Q=F if per=="all" else F[F.end<"2024-01-01"] if per=="early" else F[F.day>="2024-01-01"]
   V=W if per=="all" else W[W.end<"2024-01-01"] if per=="early" else W[W.day>="2024-01-01"]
   Q=Q.sort_values("i");n=len(Q);N=len(V)
   if not n:continue
   rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"events/{g}/{method}/{per}".encode()).digest()[:8],"little"))
   # exact current-state/year counts; the randomized windows may overlap, timing diagnostic only.
   draws={k:np.zeros(5000) for k in ["wide","wide_alpha","basket","basket_alpha"]}
   for (y,label,d),x in Q.assign(year=Q.day.str[:4]).groupby(["year","state","direction"]):
    dates=V[(V.day.str[:4]==y)&(V[col]==label)].day.tolist();k=len(x);assert len(dates)>=k
    vals=C.loc[[(g,t,d) for t in dates]]
    idx=rng.random((5000,len(dates))).argsort(axis=1)[:,:k]
    for key in draws:draws[key]+=vals[key].to_numpy()[idx].sum(axis=1)/n
   def trim(c):return float(np.sort(Q[c].to_numpy())[:-3].mean()) if n>3 else np.nan
   def dd(c):
    z=np.r_[1,np.cumprod(1+Q[c].to_numpy())];return float((z/np.maximum.accumulate(z)-1).min())
   row=dict(group=g,method=method,period=per,n=n,days=N,wide=Q.wide.mean(),wide_alpha=Q.wide_alpha.mean(),wide_etf=Q.wide_etf.mean(),wide_trim_net=trim("wide"),wide_trim_alpha=trim("wide_alpha"),wide_trim_etf=trim("wide_etf"),wide_vs_strong=Q.wide_vs_strong.mean(),wide_vs_weak=Q.wide_vs_weak.mean(),wide_vs_opp=Q.wide_vs_opp.mean(),basket=Q.basket.mean(),basket_alpha=Q.basket_alpha.mean(),basket_etf=Q.basket_etf.mean(),basket_trim_net=trim("basket"),basket_trim_alpha=trim("basket_alpha"),basket_trim_etf=trim("basket_etf"),basket_vs_opp=Q.basket_vs_opp.mean(),basket_net_per100days=Q.basket.sum()/N*100,wide_net_per100days=Q.wide.sum()/N*100,basket_compound=float(np.prod(1+Q.basket)-1),wide_compound=float(np.prod(1+Q.wide)-1),basket_dd=dd("basket"),wide_dd=dd("wide"),basket_exposure=float(Q.fraction.sum()*10/N),wide_exposure=float(Q.wide_fraction.sum()*10/N),seat_cap=float(Q.cap.sum()/max(1,Q.selected.sum())),complete_cap=int(Q.complete_cap.sum()),corp=int(Q.corp.sum()))
   for k,d in draws.items():
    val=Q[k].mean();row[k+"_random"]=float(d.mean());row[k+"_pct"]=float((d<val-1e-12).mean()+.5*(abs(d-val)<=1e-12).mean())
   results.append(row)
X=pd.DataFrame(results);X.to_csv(O/"summary.csv",index=False)
# Compare same state age, day-cluster bootstrap, excluding age 2-3 in contrast.
D["period"]=np.where(D.day<"2024-01-01","early","late")
D["bucket"]=np.select([D.age==1,D.age<=3,D.age<=10],["1","2-3","4-10"],default="11+")
D.groupby(["group","period","state","bucket"],as_index=False).agg(n=("day","count"),wide=("wide","mean"),wide_alpha=("wide_alpha","mean"),basket=("basket","mean"),basket_alpha=("basket_alpha","mean")).to_csv(O/"age_summary.csv",index=False)
age_rows=[];G=sorted(D.group.unique())
for per in periods:
 days=sorted(S.day.unique() if per=="all" else S.loc[S.end<"2024-01-01","day"].unique() if per=="early" else S.loc[S.day>="2024-01-01","day"].unique())
 Q=D[D.day.isin(days)];N=len(days);rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"age/{per}".encode()).digest()[:8],"little"));block=20;B=10000
 starts=rng.integers(0,N,size=(B,(N+block-1)//block));rem=N%block
 def bsum(a,k):return sum(np.roll(a,-j,axis=0) for j in range(k))
 for st in ("M","R"):
  x=Q[Q.state==st];age=x.pivot(index="day",columns="group",values="age").reindex(index=days,columns=G).to_numpy()
  first=age==1;later=age>=4;assert np.all(first.sum(0)>0) and np.all(later.sum(0)>0)
  for key in ("wide","wide_alpha","basket","basket_alpha"):
   a=x.pivot(index="day",columns="group",values=key).reindex(index=days,columns=G).fillna(0).to_numpy()
   f=a*first;l=a*later;F=first.astype(float);L=later.astype(float)
   ef=f.sum(0)/F.sum(0)-l.sum(0)/L.sum(0);point=ef.mean()
   def draw(m):
    if rem: return bsum(m,block)[starts[:,:-1]].sum(axis=1)+bsum(m,rem)[starts[:,-1]]
    return bsum(m,block)[starts].sum(axis=1)
   cf=draw(F);cl=draw(L);af=np.divide(draw(f),cf,out=np.full_like(cf,np.nan),where=cf>0);al=np.divide(draw(l),cl,out=np.full_like(cl,np.nan),where=cl>0)
   ci=np.nanquantile(np.nanmean(af-al,axis=1),[.025,.975])
   age_rows.append(dict(period=per,state=st,metric=key,days=N,first_n=int(F.sum()),later_n=int(L.sum()),first_mean=float((f.sum(0)/F.sum(0)).mean()),later_mean=float((l.sum(0)/L.sum(0)).mean()),difference=point,ci_low=ci[0],ci_high=ci[1],positive_groups=int((ef>0).sum())))
T=pd.DataFrame(age_rows);T.to_csv(O/"age_contrast.csv",index=False)
Gates={}
for method in methods:
 passed=[];hyp=[]
 for g in X.group.unique():
  q=X[(X.group==g)&(X.method==method)&X.period.isin(["early","late"])].sort_values("period")
  b=X[(X.group==g)&(X.method=="repeat")&X.period.isin(["early","late"])].sort_values("period")
  if len(q)==2 and len(b)==2:
   if ((q.n>=10)&(q.basket>0)&(q.basket_trim_alpha>0)&(q.basket_trim_etf>0)&(q.basket>q.basket_random)&(q.seat_cap>=.8)&(q.basket_dd.to_numpy()>=b.basket_dd.to_numpy()-1e-12)).all():passed.append(g)
   if ((q.n>=10)&(q.wide>0)&(q.wide_trim_alpha>0)&(q.wide_trim_etf>0)&(q.wide>q.wide_random)).all():hyp.append(g)
 Gates[method]=dict(basket=passed,theoretical=hyp,pass_gate=len(passed)>=5)
U=X.groupby(["method","period"],as_index=False).agg(n=("n","mean"),wide=("wide","mean"),wide_alpha=("wide_alpha","mean"),wide_trim_alpha=("wide_trim_alpha","mean"),wide_pos=("wide",lambda s:int((s>0).sum())),wide_pct=("wide_pct","mean"),basket=("basket","mean"),basket_alpha=("basket_alpha","mean"),basket_trim_alpha=("basket_trim_alpha","mean"),basket_trim_etf=("basket_trim_etf","mean"),basket_pos=("basket",lambda s:int((s>0).sum())),basket_pct=("basket_pct","mean"),basket_net_per100days=("basket_net_per100days","mean"),basket_exposure=("basket_exposure","mean"),seat_cap=("seat_cap","mean"),complete_cap=("complete_cap","sum"),basket_dd=("basket_dd","mean"))
U.to_csv(O/"aggregate.csv",index=False)
result=dict(events=len(E),blocked=len(skips),paths=len(D),gates=Gates);(O/"result.json").write_text(json.dumps(result,indent=2),encoding="utf8")
print(json.dumps(result,indent=2),flush=True)
print(U.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
print(T[T.metric.isin(["wide_alpha","basket_alpha"])].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
