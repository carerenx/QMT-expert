"""20-session price-path efficiency adaptive momentum/reversal, actual ETF simulation."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd

def module(path):
 s=importlib.util.spec_from_file_location("verified",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def efficiency(adj):
    r=np.log(adj["510300"]).diff()
    v=r.rolling(20,min_periods=20).sum().abs()/r.abs().rolling(20,min_periods=20).sum()
    md=v.shift(1).rolling(252,min_periods=252).median()
    return pd.Series(np.where(md.isna(),"unknown",np.where(v>=md,"high","low")),index=adj.index),v,md
def plan(adj,sync,policy,offset):
    s=sync.reindex(adj.index);tr=adj["510300"].pct_change(60)
    rel60=adj[["510300","510500"]].pct_change(60);rel5=adj[["510300","510500"]].pct_change(5)
    valid=s.isin(["high","low"])&tr.notna();start=int(np.flatnonzero(valid)[0]);valid.iloc[:start+offset]=False
    label=np.where(valid,np.where(tr>0,"up_","down_")+s.astype(str),"warmup")
    up=valid&tr.gt(0);target=pd.Series("",index=adj.index)
    mom=rel60.loc[up].idxmax(axis=1);rev=rel5.loc[up].idxmin(axis=1)
    if policy=="mapped":target.loc[up]=np.where(s[up]=="high",mom,rev)
    elif policy=="reverse":target.loc[up]=np.where(s[up]=="high",rev,mom)
    elif policy=="300":target.loc[up]="510300"
    elif policy=="500":target.loc[up]="510500"
    elif policy=="momentum":target.loc[up]=mom
    elif policy=="reversal":target.loc[up]=rev
    else:raise ValueError(policy)
    return pd.DataFrame(dict(state=label,state_target=target,trend_target="",base_target="",valid=valid),index=adj.index)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 m=module(a.loader);c,adj,bars,act,quality,audit=m.load(r);full,v,md=efficiency(adj);src=o/"efficiency.csv";pd.DataFrame(dict(state=full,efficiency=v,median=md)).to_csv(src)
 P=["mapped","300","500","reverse","momentum","reversal"];cut=1000;pd.testing.assert_series_equal(full.iloc[:cut],efficiency(adj.iloc[:cut])[0]);future=adj.copy();future.iloc[cut:]*=1.2;pd.testing.assert_series_equal(full.iloc[:cut],efficiency(future)[0].iloc[:cut])
 base=plan(adj,full,"mapped",0);pd.testing.assert_frame_equal(base.iloc[:cut],plan(adj.iloc[:cut],full.iloc[:cut],"mapped",0))
 mutate=full.copy();mutate.iloc[cut:]="high";pd.testing.assert_frame_equal(base.iloc[:cut],plan(adj,mutate,"mapped",0).iloc[:cut])
 # future mutation on state indexed by date (not row position relative to warmup).
 mutate=full.copy();mutate.loc[mutate.index>=adj.index[cut]]="low";pd.testing.assert_frame_equal(base.iloc[:cut],plan(adj,mutate,"mapped",0).iloc[:cut])
 rows=[];orders=[];summary=[];pairs=[];dec=[]
 for offset in (0,10):
  W={p:plan(adj,full,p,offset) for p in P};first=int(np.flatnonzero(W["mapped"].valid)[0]);ix=np.arange(first,len(adj)-1,20)
  for j in ix:dec.append(dict(date=adj.index[j],offset=offset,state=W["mapped"].state.iloc[j],**{p:W[p].state_target.iloc[j] for p in P}))
  assert all(W[p].state_target.ne("").equals(W["mapped"].state_target.ne("")) for p in P)
  for cap in (20000,30000,50000):
   for press in (False,True):
    paths={}
    for policy in P:
      z,b=m.simulate(c,W[policy],bars,act,quality,cap,"state",press,step=20);key=dict(offset=offset,capital=cap,pressure=press,policy=policy)
      for k,v in key.items():z[k]=v;b[k]=v
      rows.append(z);orders.append(b);paths[policy]=z.set_index("date").ret
      for pe,v in [("all",z),("pre2024",z[z.date<"2024-01-01"]),("2024+",z[z.date>="2024-01-01"]),("late2026",z[z.date>="2026-08-07"])]:
       if len(v):summary.append(dict(**key,period=pe,**m.stats(v),exposed=(v.qty>0).mean()))
    for policy in P[1:]:
     d=np.log1p(paths["mapped"])-np.log1p(paths[policy])
     for pe,v in [("all",d),("pre2024",d[d.index<"2024-01-01"]),("2024+",d[d.index>="2024-01-01"]),("late2026",d[d.index>="2026-08-07"])]:
      if not len(v):continue
      q=v.groupby(v.index.str[:7]).sum().to_numpy();n=len(q);rng=np.random.default_rng(20270102);i=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];z=q[i].sum(1)
      pairs.append(dict(offset=offset,capital=cap,pressure=press,control=policy,period=pe,months=n,log_alpha=q.sum(),trim3=np.sort(q)[:-3].sum() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
 A=pd.concat(rows);B=pd.concat(orders);F=pd.DataFrame(summary);G=pd.DataFrame(pairs);D=pd.DataFrame(dec)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for n,x in [("daily",A),("orders",B),("summary",F),("paired",G),("decisions",D)]:x.to_csv(o/(n+".csv"),index=False)
 (o/"proof.json").write_text(json.dumps(dict(source_sha=hashlib.sha256(src.read_bytes()).hexdigest(),accounts=len(rows),days=len(A),fills=len(B),prefix=True,future_mutation=True,decisions=len(D)),indent=2))
 print(F[(F.capital==50000)&F.pressure&(F.period.isin(["all","2024+"]))].round(4).to_string(index=False));print(G[(G.capital==50000)&G.pressure&(G.period.isin(["all","2024+"]))].round(4).to_string(index=False));print((o/"proof.json").read_text())
if __name__=="__main__":main()

