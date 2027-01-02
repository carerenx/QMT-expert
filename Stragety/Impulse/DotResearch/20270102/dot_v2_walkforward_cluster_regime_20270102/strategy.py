"""Walk-forward unsupervised regime with state-specific past action learning."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd

def module(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def centers(x):
 # Deterministic quartile medoid initialization by 60-day trend, no returns.
 order=np.argsort(x[:,1],kind="stable");c=x[order[np.rint(np.linspace(.125,.875,4)*(len(x)-1)).astype(int)]].copy()
 for _ in range(25):
    z=((x[:,None,:]-c[None,:,:])**2).sum(2).argmin(1);new=np.array([x[z==k].mean(0) if (z==k).any() else c[k] for k in range(4)])
    if np.array_equal(c,new):break
    c=new
 return c[np.argsort(c[:,1],kind="stable")]

def forecast(F,L,offset):
 X=F.to_numpy();Y=L.to_numpy();n=len(X);ok=np.isfinite(X).all(1);start=next(j for j in range(504,n) if ok[j-504:j+1].all())
 first=start+offset;rows=[]
 for t in range(first,n,5):
    tr=np.arange(t-504,t);assert ok[tr].all() and ok[t]
    mu=X[tr].mean(0);sd=X[tr].std(0);sd=np.where(sd>1e-12,sd,1.)
    v=np.clip((X[tr]-mu)/sd,-4,4);c=centers(v);z=((v[:,None]-c[None])**2).sum(2).argmin(1);cur=int(((np.clip((X[t]-mu)/sd,-4,4)-c)**2).sum(1).argmin())
    # signal at j, enter j+1 open, exit j+6 open; must be completed BEFORE t
    eligible=(tr< t-6)&((tr-first)%5==0)&np.isfinite(Y[tr]).all(1)
    both=Y[tr[eligible]];same=Y[tr[eligible&(z==cur)]]
    def choose(a,min_n):
      if len(a)<min_n:return "",[np.nan,np.nan]
      v=a.mean(0);k=int(v.argmax());return (L.columns[k] if v[k]>0 else ""),v.tolist()
    act,means=choose(same,8);pool,pm=choose(both,8)
    rows.append(dict(date=F.index[t],index=t,offset=offset,state=cur,training_first=F.index[t-504],training_last=F.index[t-1],support=len(same),pooled_support=len(both),mean300=means[0],mean500=means[1],pool300=pm[0],pool500=pm[1],action=act,pooled=pool,centers=json.dumps(c.round(8).tolist())))
 return pd.DataFrame(rows)

def signal(F,W,policy):
 target=pd.Series("",index=F.index);label=pd.Series("warmup",index=F.index);first=int(W["index"].iloc[0])
 for q in W.itertuples():
    if policy=="state":act=q.action
    elif policy=="pooled":act=q.pooled
    elif policy in ("active300","active500"):act="510"+policy[6:] if q.action else ""
    elif policy in ("all300","all500"):act="510"+policy[3:]
    else:raise ValueError(policy)
    target.iloc[q.index:min(q.index+5,len(F))]=act;label.iloc[q.index:min(q.index+5,len(F))]=str(q.state)
 return pd.DataFrame(dict(state=label,state_target=target,trend_target="",base_target="",valid=np.arange(len(F))>=first),index=F.index)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 m=module(a.loader);cl,adj,bars,ac,quality,audit=m.load(r);B=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");B=B[B.excluded_group==-1].set_index("date");q=pd.read_csv(r/"dot_v2_market_synchrony_state_20270102"/"synchrony_daily.csv");q=q[q.omit==-1].set_index("date")
 x=np.log(adj["510300"]);F=pd.DataFrame(dict(ret20=x.diff(20),ret60=x.diff(60),vol20=x.diff().rolling(20).std(),breadth=B.b20.reindex(x.index),sync=q.sync.reindex(x.index)),index=x.index)
 L=pd.DataFrame(index=x.index)
 for c in ("510300","510500"):
    op=pd.Series(bars[c][:,0,0],index=x.index)*adj[c]/cl[c];op=op.where(quality[c]);L[c]=op.shift(-6)/op.shift(-1)-1-.004
 F.to_csv(o/"features.csv");L.to_csv(o/"training_labels.csv")
 W=[];rows=[];orders=[];summary=[];paired=[];cut=1100
 for offset in (0,2):
  w=forecast(F,L,offset);u=forecast(F.iloc[:cut],L.iloc[:cut],offset);pd.testing.assert_frame_equal(w[w["index"]<cut].reset_index(drop=True),u,check_exact=True)
  # Poison future features and labels. No past decisions may change.
  xx=F.copy();yy=L.copy();xx.iloc[cut:]=123.;yy.iloc[cut:]=-.5
  z=forecast(xx,yy,offset);pd.testing.assert_frame_equal(w[w["index"]<cut].reset_index(drop=True),z[z["index"]<cut].reset_index(drop=True),check_exact=True)
  W.append(w)
  for cap in (20000,30000,50000):
   for press in (False,True):
    paths={}
    for pol in ("state","pooled","active300","active500","all300","all500"):
     sig=signal(F,w,pol);a0,b=m.simulate(cl,sig,bars,ac,quality,cap,"state",press,step=1);key=dict(offset=offset,capital=cap,pressure=press,policy=pol)
     for k,v in key.items():a0[k]=v;b[k]=v
     rows.append(a0);orders.append(b);paths[pol]=a0.set_index("date").ret
     for pe,v in [("all",a0),("2024+",a0[a0.date>="2024-01-01"]),("late2026",a0[a0.date>="2026-08-07"])]:
      if len(v):summary.append(dict(**key,period=pe,**m.stats(v),exposed=(v.qty>0).mean()))
    for ctrl in ("pooled","active300","active500","all300","all500"):
     d=np.log1p(paths["state"])-np.log1p(paths[ctrl])
     for pe,v in [("all",d),("2024+",d[d.index>="2024-01-01"]),("late2026",d[d.index>="2026-08-07"])]:
      if not len(v):continue
      q=v.groupby(v.index.str[:7]).sum().to_numpy();n=len(q);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];z=q[ix].sum(1)
      paired.append(dict(offset=offset,capital=cap,pressure=press,control=ctrl,period=pe,months=n,alpha=q.sum(),trim3=np.sort(q)[:-3].sum() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 A=pd.concat(rows);B=pd.concat(orders);W=pd.concat(W);S=pd.DataFrame(summary);P=pd.DataFrame(paired)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for n,v in [("daily",A),("orders",B),("decisions",W),("summary",S),("paired",P)]:v.to_csv(o/(n+".csv"),index=False)
 (o/"proof.json").write_text(json.dumps(dict(accounts=len(rows),days=len(A),fills=len(B),decisions=len(W),prefix=True,future_mutation=True,feature_sha=hashlib.sha256((o/"features.csv").read_bytes()).hexdigest(),decision_sha=hashlib.sha256((o/"decisions.csv").read_bytes()).hexdigest()),indent=2))
 print(W.groupby(["offset","action"]).size());print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(4).to_string(index=False));print(P[(P.capital==50000)&P.pressure&(P.period=="all")].round(4).to_string(index=False));print((o/"proof.json").read_text())
if __name__=="__main__":main()

