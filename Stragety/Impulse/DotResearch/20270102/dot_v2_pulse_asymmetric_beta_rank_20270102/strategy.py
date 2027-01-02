"""Point-in-time asymmetric beta ranks, frozen before daily-opening proxy."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("v",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def beta(x,y):
 z=x-x.mean();return (z[:,None]*(y-y.mean(0))).sum(0)/(z@z)
def scores(x,y):
 u=x>0;d=x<0
 if min(u.sum(),d.sum())<15:return None
 b=beta(x,y);bu=beta(x[u],y[u]);bd=beta(x[d],y[d]);wu=u.sum()/(u.sum()+20);wd=d.sum()/(d.sum()+20)
 return wu*bu+(1-wu)*b,wd*bd+(1-wd)*b,b
def proxy(j,ix,cap,pressure,mode,lot,A):
 hold=12 if mode=="dip" else 3;rate=.004 if pressure else .002;bu=cap*(.5 if mode=="dip" else 1)/5;en=j+1;due=en+hold;C=A["close"];R=A["preclose"];O=A["open"];T=A["trade"];nav=cap;seats=0;used=0.;unknown=False
 for k in ix:
  p=float(O[en,k]);r=float(R[en,k])
  if T[en,k]!=1 or not 3<p<90 or not np.isfinite(r) or r<=0 or p>=r*1.095:continue
  n=(bu-5)/(p*(1+rate))
  if lot:n=int(n/100)*100
  if n<=0:continue
  seats+=1;gross=n*p;used+=gross
  ex=next((t for t in range(due,min(due+5,len(C))) if T[t,k]==1 and np.isfinite(O[t,k]) and np.isfinite(R[t,k]) and R[t,k]>0 and O[t,k]>R[t,k]*.905),-1)
  if ex<0:unknown=True;continue
  v=C[en+1:ex,k];ref=R[en+1:ex,k];q=T[en+1:ex,k]
  good=np.isfinite(v)&np.isfinite(ref)&(v>0)&(ref>0)&((q==1)|((q==0)&(abs(v/ref-1)<1e-7)))
  if not good.all() or not np.isfinite(C[en,k]) or C[en,k]<=0:unknown=True;continue
  ratio=np.exp(np.log(float(C[en,k])/p)+np.log(v.astype(float)/ref.astype(float)).sum()+np.log(float(O[ex,k])/float(R[ex,k])));end=gross*ratio;nav+=end-gross-rate*(gross+end)-10
 return (nav/cap-1 if not unknown else np.nan),seats,used/cap,unknown
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={c:i for i,c in enumerate(C)};arrays={k:A[k] for k in ("close","preclose","open","trade")}
 b=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,actions,quality,audit=b.load(r);assert D==cl.index.tolist();market=np.log(adj["510300"]).diff().to_numpy()
 f=r/"dot_v2_pulse_affordable_rank_selection_20270102"/"rank_freeze.csv";h=json.loads((f.parent/"rank_freeze.json").read_text());assert hashlib.sha256(f.read_bytes()).hexdigest()==h["sha256"];R=pd.read_csv(f,dtype={"code":str})
 rows=[];targets=[];skips=[]
 for (date,group),g in R.groupby(["date","group"],sort=True):
  j=di[date];mode=g.mode.iloc[0] if isinstance(g.mode,pd.Series) else g["mode"].iloc[0]
  if j<61:skips.append(dict(date=date,group=group,reason="60_day_warmup"));continue
  ix=np.array([ci[c] for c in g.symbol]);q=arrays["close"][j-60:j,ix];ref=arrays["preclose"][j-60:j,ix];t=arrays["trade"][j-60:j,ix]
  with np.errstate(invalid="ignore",divide="ignore"):
   valid=np.isfinite(q)&np.isfinite(ref)&(q>0)&(ref>0)&((t==1)|((t==0)&(abs(q/ref-1)<1e-7)))
   lr=np.log(q.astype(float)/ref.astype(float))
  ok=valid.all(0)&(q[-1]>3)&(q[-1]<90);g=g.loc[ok].copy();ix=ix[ok];lr=lr[:,ok]
  if len(ix)<20:skips.append(dict(date=date,group=group,reason="under20"));continue
  s=scores(market[j-60:j],lr)
  if s is None:skips.append(dict(date=date,group=group,reason="sign_n_under15"));continue
  up,down,pool=s;sc=up-down if mode=="dip" else up
  g["beta_up"]=up;g["beta_down"]=down;g["beta_pool"]=pool;g["asym_score"]=sc
  g=g.sort_values(["asym_score","symbol"],ascending=[False,True]);g["new_rank"]=np.arange(1,len(g)+1)
  rows.extend(g[["date","group","mode","symbol","rank","new_rank","beta_up","beta_down","beta_pool","asym_score","score","ref"]].to_dict("records"))
  for arm,h0 in [("asym",g.head(5)),("control",g.sort_values("rank").head(5))]:
   targets.append(dict(date=date,group=group,mode=mode,arm=arm,picks=" ".join(h0.symbol),eligible=len(g)))
 R1=pd.DataFrame(rows);T1=pd.DataFrame(targets);R1.to_csv(o/"frozen_ranks.csv",index=False);T1.to_csv(o/"frozen_targets.csv",index=False);pd.DataFrame(skips).to_csv(o/"skips.csv",index=False);qsha=hashlib.sha256((o/"frozen_targets.csv").read_bytes()).hexdigest();rsha=hashlib.sha256((o/"frozen_ranks.csv").read_bytes()).hexdigest();(o/"freeze.json").write_text(json.dumps(dict(target_sha=qsha,rank_sha=rsha,dates=T1.date.nunique(),source_sha=h["sha256"]),indent=2))
 # Only after recording freeze: evaluate matched daily-opening counterfactual.
 rows=[]
 for e in T1.itertuples():
  j=di[e.date];ix=[ci[c] for c in e.picks.split()]
  for cap in (30000,50000):
   for pressure in (False,True):
    for lot in (False,True):
     ret,seats,used,unknown=proxy(j,ix,cap,pressure,e.mode,lot,arrays);rows.append(dict(date=e.date,group=e.group,mode=e.mode,arm=e.arm,capital=cap,pressure=pressure,lot=lot,ret=ret,seats=seats,used=used,unknown=unknown))
 Z=pd.DataFrame(rows);Z.to_csv(o/"paths.csv",index=False);K=["date","group","mode","capital","pressure","lot"];P=Z[Z.arm=="asym"].merge(Z[Z.arm=="control"],on=K,suffixes=("_new","_base"));P["delta"]=P.ret_new-P.ret_base;P["seats_delta"]=P.seats_new-P.seats_base;P["used_delta"]=P.used_new-P.used_base;P.to_csv(o/"paired.csv",index=False);S=[]
 for key,g in P.groupby(["capital","pressure","lot","mode"]):
  for pe,q in [("all",g),("2024+",g[g.date>="2024-01-01"]),("2026",g[g.date>="2026-01-01"])]:
   q=q.dropna(subset=["delta"]);n=len(q)
   if not n:continue
   x=q.delta.to_numpy();bl=pd.DataFrame(dict(block=[di[d]//60 for d in q.date],r=x)).groupby("block").r.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(bl),(10000,len(bl)));z=bl[ix].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(capital=key[0],pressure=key[1],lot=key[2],mode=key[3],period=pe,dates=n,base=q.ret_base.mean(),new=q.ret_new.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975),seats=q.seats_delta.mean(),used=q.used_delta.mean()))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);print(S[(S.pressure)&(S.period.isin(["all","2024+"]))].round(5).to_string(index=False));print(dict(ranks=len(R1),targets=len(T1),paths=len(Z),unpriced=int(Z.unknown.sum())))
if __name__=="__main__":main()
