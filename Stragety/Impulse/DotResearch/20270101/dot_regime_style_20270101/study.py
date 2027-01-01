from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_regime_style_20270101"
sys.path.insert(0,str(R/"lib"));import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(R/"v64/data/calendar.csv",parse_dates=["date"]).date)
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
start=days.get_loc("2021-01-06"); sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)
assert len(days)==1598 and (end<len(days)).all()
folders=[("original","v64/data",105),("E","v73/E/data",134),("F","v73/F/data",123),("C","v73/C/data",127),("D","v73/D/data",123),("V84","v84/data",257),("peer72","audit72/peer/data",103)]
def actions(f):
 x=pd.read_csv(f/"actions.csv",dtype={"code":str});x.date=pd.to_datetime(x.date);return {str(c):z for c,z in x.groupby("code")}
def read(c,f,act):
 t=pq.ParquetFile(f/(c+".pq")).read(columns=["timestamp","close","volume","turnover"])
 assert pd.DatetimeIndex(t["timestamp"].to_numpy()).equals(expected),c
 p,v,amt=[t[k].to_numpy().reshape(-1,241) for k in ["close","volume","turnover"]]
 if c!="510300":p=p.round(2)
 assert np.isfinite(p).all() and (p>0).all() and np.isfinite(v).all() and (v>=0).all()
 close=p[:,-1];ca=np.zeros(len(days));sp=np.ones(len(days))
 for x in act.get(c,pd.DataFrame()).itertuples():
  j=days.get_loc(x.date);ca[j]=x.cash;sp[j]=x.split
 ref=(np.r_[close[0],close[:-1]]-ca)/sp
 special={"000728":("2020-10-22",9.36),"600179":("2020-12-07",5.09)}
 if c in special: d,val=special[c];ref[days.get_loc(d)]=val
 assert (ref>0).all()
 ratio=close/ref;adj=np.cumprod(ratio);scale=np.r_[adj[0],adj[:-1]]/ref
 a=pd.Series(adj);r10=(a.shift(1)/a.shift(11)-1).to_numpy();r10old=(a.shift(11)/a.shift(21)-1).to_numpy();r20=(a.shift(1)/a.shift(21)-1).to_numpy()
 liq=pd.Series(amt.sum(axis=1)).rolling(20).median().shift(1).to_numpy();vol=pd.Series(np.log(ratio)).rolling(20).std().shift(1).to_numpy()
 last=np.r_[np.nan,close[:-1]];past=(liq>=1e8)&(last>3)&(last<90)&np.isfinite(r20)
 qual=(liq>=1e8)&(p[:,30]>3)&(p[:,30]<90)&(v[:,30]>0)&(np.abs(p[:,30]/ref-1)<.093)&np.isfinite(vol)&(vol>0)
 returns=(scale[end]*p[end,40])/(scale[sched]*p[sched,41])-1
 q=np.floor(10000/p[sched,41]/100)*100
 bc=np.minimum(v[sched,40],v[sched,41])*.01;sc=np.minimum(v[end,39],v[end,40])*.01
 ok=(q>=100)&(q<=bc)&(q<=sc)&(np.abs(p[end,40]/ref[end]-1)<.093)
 corp=np.cumsum((ca!=0)|(sp!=1));corp=(corp[end]>corp[sched])
 # qualification only on decisions, label separately.
 return dict(r10=r10[sched],old=r10old[sched],r20=r20[sched],vol=vol[sched],past=past[sched],qual=qual[sched],returns=returns,cap=ok,corp=corp)
EF=read("510300",R/"v64/data",actions(R/"v64/data"))
allrows=[];sentinel={};groups={};used=set()
for group,path,n in folders:
 f=R/path;au=pd.read_csv(f/"audit.csv",dtype={"code":str});codes=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300")
 assert len(codes)==n and not set(codes)&used;used.update(codes);ac=actions(f)
 arr=[]
 for k,c in enumerate(codes):
  arr.append(read(c,f,ac))
  if (k+1)%60==0:print(group,k+1,flush=True)
 M={key:np.stack([z[key] for z in arr],axis=1) for key in arr[0]}
 rows=[]
 for j,i in enumerate(sched):
  q=M["qual"][j]&np.isfinite(M["r10"][j]);ix=np.flatnonzero(q)
  scores=(M["r10"][j]-EF["r10"][j])/np.where(M["vol"][j]>0,M["vol"][j],np.nan)
  order=sorted(ix,key=lambda k:(-scores[k],codes[k])); assert len(order)>=10,(group,i,len(order))
  top=order[:5];bottom=order[-5:];r=M["returns"][j];r10=M["r10"][j];old=M["old"][j];past=M["past"][j]
  valid=past&np.isfinite(r10)&np.isfinite(old)
  corr=pd.Series(r10[valid]).rank().corr(pd.Series(old[valid]).rank())
  breadth=float((M["r20"][j,past]>0).mean())
  z=dict(group=group,j=j,start=str(days[i].date()),end=str(days[end[j]].date()),qual=len(ix),momentum=float(r[top].mean()),reversal=float(r[bottom].mean()),whole=float(r[ix].mean()),mom_cap=int(M["cap"][j,top].sum()),rev_cap=int(M["cap"][j,bottom].sum()),mom_corp=int(M["corp"][j,top].sum()),rev_corp=int(M["corp"][j,bottom].sum()),mom_codes=" ".join(codes[k] for k in top),rev_codes=" ".join(codes[k] for k in bottom),breadth=breadth,corr=float(corr),past_n=int(valid.sum()))
  rows.append(z);allrows.append(z)
 groups[group]=pd.DataFrame(rows)
 print(group,"windows",len(rows),flush=True)
assert len(used)==972
A=pd.DataFrame(allrows);A.to_csv(O/"factor_paths.csv",index=False)
S=groups["V84"].set_index("j");T=groups["peer72"].set_index("j")
state=[]
for j in range(N):
 b=(S.loc[j,"breadth"]+T.loc[j,"breadth"])/2; e=EF["r20"][j]
 risk="bull" if e>0 and b>=.6 else "bear" if e<0 and b<=.4 else "mixed"
 cs=[S.loc[j,"corr"],T.loc[j,"corr"]];structure="M" if min(cs)>0 else "R" if max(cs)<0 else "C"
 inds=list(range(max(0,j-7),j-1));assert all(end[k]<sched[j] for k in inds)
 if len(inds)==6:
  x=[float((z.loc[inds,"momentum"]-z.loc[inds,"reversal"]).mean()) for z in [S,T]]
  payoff="M" if min(x)>0 else "R" if max(x)<0 else "C"
 else:x=[np.nan,np.nan];payoff="W"
 state.append(dict(j=j,start=str(days[sched[j]].date()),end=str(days[end[j]].date()),breadth=b,etf_r20=e,market=risk,struct=structure,payoff=payoff,corr_v84=cs[0],corr_peer=cs[1],pay_v84=x[0],pay_peer=x[1],history_n=len(inds),last_matured=str(days[end[inds[-1]]].date()) if inds else "",etf_fwd=EF["returns"][j]))
ST=pd.DataFrame(state);ST.to_csv(O/"states.csv",index=False)
B=A.merge(ST,on=["j","start","end"],validate="many_to_one",suffixes=("_pool",""));B=B[(B.group.isin(["original","E","F","C","D"]))&(B.payoff!="W")].copy()
B["period"]=np.where(B.start<"2024-01-01","early","late")
policy={"fixed_m":"M","fixed_r":"R","market_map":np.where(B.market=="bull","M",np.where(B.market=="bear","C","R")),"structure":B.struct,"payoff":B.payoff,"structure_risk":np.where(B.market=="bear","C",B.struct),"payoff_risk":np.where(B.market=="bear","C",B.payoff)}
# rows are held-out pools only. Reuse exact date labels. No target pool enters sentinel state.
for name,arr in policy.items():B[name]=arr
B.to_csv(O/"evaluation_paths.csv",index=False)
summ=[];cond=[]
for (g,),_ in []:pass
for g,W in B.groupby("group"):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  Q=Q.sort_values("j");n=len(Q)
  for typ in ["market","struct","payoff"]:
   for st,x in Q.groupby(typ):
    r=x.momentum-x.reversal
    cond.append(dict(group=g,period=per,axis=typ,state=st,n=len(x),momentum=x.momentum.mean(),reversal=x.reversal.mean(),spread=r.mean(),mom_alpha=(x.momentum-x.whole).mean(),rev_alpha=(x.reversal-x.whole).mean(),whole=x.whole.mean(),etf=x.etf_fwd.mean()))
  for cost in [.003,.006]:
   m=Q.momentum.to_numpy()-cost;r=Q.reversal.to_numpy()-cost;whole=Q.whole.to_numpy()-cost
   for name in policy:
    choice=Q[name].to_numpy();on=choice!="C";cm=choice=="M";cr=choice=="R";actual=np.where(cm,m,np.where(cr,r,0));expected=whole*on;delta=actual-expected
    same_m=m*on;same_r=r*on
    ye=Q.start.str[:4].to_numpy();draws=np.zeros(5000)
    rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"regime/{g}/{per}/{cost}/{name}".encode()).digest()[:8],"little"))
    for y in np.unique(ye):
     ix=np.flatnonzero(ye==y)
     # shuffle allocations within calendar year, preserving exact M/R/cash counts
     for t in range(5000):
      ch=rng.permutation(choice[ix]);draws[t]+=np.where(ch=="M",m[ix],np.where(ch=="R",r[ix],0)).sum()/n
    pct=(draws<actual.mean()-1e-12).mean()+.5*(abs(draws-actual.mean())<=1e-12).mean()
    eq=np.r_[1,np.cumprod(1+actual)];base=np.r_[1,np.cumprod(1+m)]
    caps=np.where(cm,Q.mom_cap,np.where(cr,Q.rev_cap,0))
    row=dict(group=g,period=per,cost=cost,policy=name,n=n,invested=int(on.sum()),mom=int(cm.sum()),rev=int(cr.sum()),mean=actual.mean(),net_invested=actual[on].mean() if on.any() else None,vs_whole=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else None,vs_same_m=(actual-same_m).mean(),vs_same_r=(actual-same_r).mean(),random=draws.mean(),random_delta=actual.mean()-draws.mean(),percentile=pct,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),base_m_dd=(base/np.maximum.accumulate(base)-1).min(),complete_cap=int(((caps==5)&on).sum()),corporate=int(np.where(cm,Q.mom_corp,np.where(cr,Q.rev_corp,0)).sum()))
    summ.append(row)
C=pd.DataFrame(cond);C.to_csv(O/"conditioned.csv",index=False);X=pd.DataFrame(summ);X.to_csv(O/"summary.csv",index=False)
gr={}
for name in policy:
 passes=[]
 for g in B.group.unique():
  z=X[(X.group==g)&(X.policy==name)&(X.cost==.006)&X.period.isin(["early","late"])]
  if ((z.invested>=10)&(z["mean"]>0)&(z.random_delta>0)&(z.vs_same_m>0)&(z.vs_same_r>0)&(z.trim3>0)&(z.dd>=z.base_m_dd-1e-12)).all():passes.append(g)
 gr[name]=dict(groups=passes,pass_gate="original" in passes and len(passes)>=4)
res=dict(stocks=len(used),windows=N,matured_windows=int((ST.payoff!="W").sum()),paths=len(A),evaluation_paths=len(B),gate=gr,states={a:ST[ST.payoff!="W"][a].value_counts().to_dict() for a in ["market","struct","payoff"]})
(O/"result.json").write_text(json.dumps(res,indent=2),encoding="utf8")
print(json.dumps(res,indent=2),flush=True)
print(X[(X.cost==.006)&(X.period=="all")][["group","policy","invested","mean","vs_whole","trim3","vs_same_m","vs_same_r","percentile","dd","complete_cap"]].to_string(index=False,float_format=lambda x:f"{x*100:.3f}"),flush=True)
print(C[(C.group=="original")&(C.period=="all")].to_string(index=False,float_format=lambda x:f"{x*100:.3f}"),flush=True)
