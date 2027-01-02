
"""Study 452: lagged U.S. Treasury short-rate and curve slope regimes, actual ETF research."""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import numpy as np,pandas as pd
CODES=("510300","510500")
POLICIES=("mapped","same300","same500","inverse","rate_only","slope_only","all_in_mapped","local_trend","passive300","passive500")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def risk_source(r,o,m):
 P=[o/"dgs2_fred.csv",o/"dgs10_fred.csv",o/"treasury_archive.csv"]
 s=m.fred(P[0],"DGS2");l=m.fred(P[1],"DGS10")
 a=pd.read_csv(P[2]);a.index=pd.to_datetime(a.Date,format="%m/%d/%y");a=a.sort_index()
 a2=pd.to_numeric(a["2 Yr"],errors="coerce");a10=pd.to_numeric(a["10 Yr"],errors="coerce")
 V=pd.concat([s,l,a2,a10],axis=1,sort=True).loc["2019-01-01":"2026-12-31"];V.columns=["short","long","a2","a10"]
 both=V.short.notna()&V.long.notna()
 p2=V.short.notna()&V.a2.notna();p10=V.long.notna()&V.a10.notna();a2ok=abs(V.short-V.a2)<=.0051;a10ok=abs(V.long-V.a10)<=.0051
 v=V.loc[both&(~p2|a2ok)&(~p10|a10ok)].copy()
 dy=v.short.diff(20);ds=(v.long-v.short).diff(20)
 state=np.where(dy<0,np.where(ds>0,"bull_steepen",np.where(ds<0,"bull_flatten","neutral")),np.where(dy>0,np.where(ds<0,"bear_flatten",np.where(ds>0,"bear_steepen","neutral")),"neutral"))
 state=np.where(dy.notna()&ds.notna(),state,"unknown")
 # FRED daily release can be next US business day: deliberately add one further published US-session lag.
 known=(v.index[1:]+pd.Timedelta(hours=19)).tz_localize("America/New_York").tz_convert("Asia/Shanghai")
 Z=pd.DataFrame(dict(state=state[:-1],us_date=v.index[:-1].strftime("%Y-%m-%d")),index=known)
 return Z,dict(sessions=len(v),archive_2_pairs=int(p2.sum()),archive_2_agree=int((p2&a2ok).sum()),archive_10_pairs=int(p10.sum()),archive_10_agree=int((p10&a10ok).sum()),lag_one_us_session=True,source_sha={p.name:sha(p) for p in P})

def plan(adj,F,policy,offset):
 state=F.state;first=int(np.flatnonzero(F.valid)[0])+offset;valid=pd.Series(True,index=adj.index);valid.iloc[:first]=False
 active=valid&F.valid&((state!="bear_flatten")|F.local_trend)
 normal=state=="bull_steepen";t=pd.Series("",index=adj.index)
 if policy=="mapped":t.loc[active]=np.where(normal[active],"510500","510300")
 elif policy=="inverse":t.loc[active]=np.where(normal[active],"510300","510500")
 elif policy=="same300":t.loc[active]="510300"
 elif policy=="same500":t.loc[active]="510500"
 elif policy=="rate_only":t.loc[active]=np.where(state[active].isin(["bull_steepen","bull_flatten"]),"510500","510300")
 elif policy=="slope_only":t.loc[active]=np.where(state[active].isin(["bull_steepen","bear_steepen"]),"510500","510300")
 elif policy=="all_in_mapped":t.loc[valid&F.valid]=np.where(normal[valid&F.valid],"510500","510300")
 elif policy=="local_trend":t.loc[valid&F.local_trend]="510300"
 elif policy=="passive300":t.loc[valid]="510300"
 elif policy=="passive500":t.loc[valid]="510500"
 else:raise ValueError(policy)
 return pd.DataFrame(dict(state=state.where(valid,"warmup"),state_target=t,valid=valid),index=adj.index)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,_=m.load(r);meta=x.repair_sources(r,o,cl,bars,q);pd.testing.assert_frame_equal(pd.read_csv(o/"source_recovery.csv"),pd.read_csv(r/"dot_v2_global_vol_curve_regime_20270102"/"source_recovery.csv"))
 us,proof=risk_source(r,o,x);F=x.features(adj,us);cut=1000;pd.testing.assert_frame_equal(F.iloc[:cut],x.features(adj.iloc[:cut],us));u2=us.copy();u2.loc[u2.index>pd.Timestamp(adj.index[cut-1]).tz_localize("Asia/Shanghai")+pd.Timedelta(hours=15),"state"]="bear_flatten";pd.testing.assert_frame_equal(F.iloc[:cut],x.features(adj,u2).iloc[:cut])
 F.to_csv(o/"state_calendar.csv");R=[];O=[];S=[];K=[];D=[];T=[]
 for offset in (0,10):
  W={p:plan(adj,F,p,offset) for p in POLICIES};first=int(np.flatnonzero(W["mapped"].valid)[0])
  for p in POLICIES:pd.testing.assert_frame_equal(W[p].iloc[:cut],plan(adj.iloc[:cut],F.iloc[:cut],p,offset))
  for p in ("same300","same500","inverse","rate_only","slope_only"):assert W[p].state_target.ne("").equals(W["mapped"].state_target.ne(""))
  for j in range(first,len(adj)-1,20):D.append(dict(signal_date=adj.index[j],offset=offset,state=F.state.iloc[j],us_date=F.us_date.iloc[j],**{p:W[p].state_target.iloc[j] for p in POLICIES}))
  for cap in (30000,50000):
   for pressure in (False,True):
    paths={}
    for p in POLICIES:
     v,b=x.execute(cl,W[p],bars,acts,q,cap,pressure,step=20);key=dict(offset=offset,capital=cap,pressure=pressure,policy=p);paths[p]=v.set_index("date").ret
     for n,k in key.items():v[n]=k;b[n]=k
     R.append(v);O.append(b)
     for period,z in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(z),turnover=z.gross_turn.sum()/cap,fees=z.fees.sum()/cap,active=(z.qty>0).mean()))
      for state,s in z.groupby("state"):
       T.append(dict(**key,period=period,state=state,days=len(s),log_return=float(np.log1p(s.ret).sum()),fees=s.fees.sum()/cap))
    for p in POLICIES[1:]:
     d=np.log1p(paths["mapped"])-np.log1p(paths[p])
     for period,z in [("all",d),("pre2024",d[d.index<"2024-01-01"]),("2024+",d[d.index>="2024-01-01"]),("2026",d[d.index>="2026-01-01"])]:
      v=z.groupby(z.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];a0=v[ix].sum(1)
      K.append(dict(offset=offset,capital=cap,pressure=pressure,period=period,control=p,months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(a0,.025),hi=np.quantile(a0,.975)))
 A=pd.concat(R);B=pd.concat(O);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);T=pd.DataFrame(T)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for offset,z in B.groupby("offset"):assert set(z.signal_date).issubset(set(D[D.offset==offset].signal_date))
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("state_attribution",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof.update(states=F.state.value_counts().to_dict(),accounts=len(R),days=len(A),fills=len(B),maxerr=float(A.error.max()),decisions=len(D),prefix=True,source_recovery_exact=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&S.pressure&(S.period.isin(["all","2024+"]))].round(4).to_string(index=False));print(K[(K.capital==50000)&K.pressure&(K.period=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

