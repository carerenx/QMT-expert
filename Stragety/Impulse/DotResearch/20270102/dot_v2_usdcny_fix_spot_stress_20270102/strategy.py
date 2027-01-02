"""Study487: official daily USD/CNY fix versus traded reference stress."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("joint","premium_only","intraday_only","fix_depreciation","lagged","local","passive")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def market(V):
 v=V.copy().sort_values("date").set_index("date");assert v.index.is_unique
 # 14:00 intraday market price vs 09:15 official fixing; 15:00 never used.
 for k in ("fix","rate10","rate14"):v.loc[v[k]<=0,k]=np.nan
 v["premium"]=np.log(v.rate14/v.fix)
 v["premium_smooth"]=v.premium.rolling(5,min_periods=3).median()
 v["premium_threshold"]=v.premium_smooth.shift(1).rolling(60,min_periods=50).quantile(.8)
 v["premium_high"]=v.premium_smooth>v.premium_threshold
 v["intraday_delta"]=np.log(v.rate14/v.rate10)
 v["intraday_depr"]=v.intraday_delta>0
 v["fix_depr"]=np.log(v.fix/v.fix.shift(20))>0
 v["valid"]=v[["rate10","rate14","fix","premium_smooth","premium_threshold"]].notna().all(axis=1)
 v["state"]=np.select([v.premium_high&v.intraday_depr,v.premium_high, v.intraday_depr],["confirmed_fx_stress","weak_spot_vs_fix","intraday_depreciation"],default="normal")
 v.loc[~v.valid,"state"]="unknown"
 return v
def features(v,adj):
 F=v.reindex(adj.index).copy();F["valid"]=F.valid.fillna(False).astype(bool);F["state"]=F.state.fillna("unknown")
 for k in ("premium_high","intraday_depr","fix_depr"):F[k]=F[k].fillna(False).astype(bool)
 F["local_trend"]=np.log(adj[["510300","510500"]]/adj[["510300","510500"]].shift(60)).mean(axis=1)>0
 return F
def plan(F,code,off,p):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=F.index)
 active=valid&F.state.ne("confirmed_fx_stress")
 if p=="premium_only":active=valid&(~F.premium_high|~F.valid)
 elif p=="intraday_only":active=valid&(~F.intraday_depr|~F.valid)
 elif p=="fix_depreciation":active=valid&(~F.fix_depr|~F.valid)
 elif p=="lagged":
  old=active.copy();active=old.shift(5,fill_value=False);active.iloc[:first+5]=old.iloc[:first+5]
 elif p=="local":active=valid&F.local_trend
 elif p=="passive":active=valid
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index),set(range(first,len(F)-1,5))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_usdcny_fix_spot_official_20270102"/"daily_usdcny.csv";V=pd.read_csv(src);assert V.date.is_unique and len(V)>2500
 v=market(V);cut=V.index[V.date=="2023-01-03"][0];pd.testing.assert_frame_equal(v.iloc[:cut],market(V.iloc[:cut]))
 t=V.copy();t.loc[cut:,["rate10","rate14","fix"]]=100;pd.testing.assert_frame_equal(v.iloc[:cut],market(t).iloc[:cut])
 old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py")
 data0,adj0,ac0,audit=old.prepare(r,r/"dot_v2_older_independent_source_20270102");audit.to_csv(o/"older_source_audit.csv",index=False);adj0=adj0.loc[adj0.index<="2019-12-31"]
 cl,adj,bars,ac1,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;ac1["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 data1={c:pd.DataFrame(dict(open=bars[c][:,0,0],close=cl[c],volume=np.where(q[c],bars[c][:,:,4].sum(1),0)),index=cl.index) for c in CODES}
 R=[];B=[];S=[];K=[];D=[];CAL=[];actual={}
 for source,A,data,ac in [("old_proxy",adj0,data0,ac0),("recent_actual",adj,None,ac1),("recent_proxy",adj,data1,ac1)]:
  F=features(v,A);F.to_csv(o/(source+"_calendar.csv"),index_label="date");idx=A.index
  for off in range(5):
   for code in CODES:
    W={p:plan(F,code,off,p) for p in POLICIES};n=min(len(F)-1,900)
    if n>np.flatnonzero(F.valid)[0]+off:
     for p in POLICIES:pd.testing.assert_frame_equal(W[p][0].iloc[:n],plan(F.iloc[:n],code,off,p)[0])
    first=int(np.flatnonzero(W["joint"][0].valid)[0])
    for i in sorted(W["joint"][1]):D.append(dict(source=source,offset=off,code=code,date=idx[i],state=F.state.iloc[i],**{p:W[p][0].state_target.iloc[i] for p in POLICIES}))
    for cap in (30000,50000):
     for slip in ((.0015,.003) if source=="old_proxy" else (.0015,)):
      paths={};pols=POLICIES if source!="recent_proxy" else ("joint","passive")
      for p in pols:
       sig,Q=W[p]
       if source=="recent_actual":a,b=x.execute(cl,sig,bars,ac,q,cap,True,step=5)
       else:a,b=base.simulate(data[code],sig,ac[code],code,cap,Q,slip)
       key=dict(source=source,offset=off,code=code,capital=cap,slip=slip,policy=p);paths[p]=a.set_index("date").ret
       for k,j in key.items():a[k]=j;b[k]=j
       R.append(a);B.append(b)
       for win,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        g=a if start is None else a[a.date>=start];S.append(dict(**key,window=win,**base.stats(g,cap)))
       k0=(off,code,cap,p)
       if source=="recent_actual":actual[k0]=paths[p]
       if source=="recent_proxy":
        aa=actual[k0];assert aa.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+aa)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=aa.corr(paths[p])))
      for p in pols[1:]:
       aa=paths["joint"];bb=paths[p];assert aa.index.equals(bb.index)
       for win,start in [("all",None),("later","2017-01-01" if source=="old_proxy" else "2024-01-01")]:
        mask=np.ones(len(aa),bool) if start is None else aa.index>=start;K.append(dict(source=source,offset=off,code=code,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);B=pd.concat(B,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for (src,code,cap,slip,win,p),g in S.groupby(["source","code","capital","slip","window","policy"]):
  T.append(dict(kind="absolute",source=src,code=code,capital=cap,slip=slip,window=win,policy=p,median=g.net.median(),best=g.net.max(),worst=g.net.min(),dd=g.dd.median(),active=g.active.median()))
 for (src,code,cap,slip,win,p),g in K.groupby(["source","code","capital","slip","window","control"]):
  T.append(dict(kind="relative",source=src,code=code,capital=cap,slip=slip,window=win,policy=p,median=g.log_alpha.median(),best=g.log_alpha.max(),worst=g.log_alpha.min(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,a in [("daily",R),("orders",B),("summary",S),("paired",K),("decisions",D),("proxy_calibration",CAL),("phase_summary",T)]:a.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(B),maxerr=float(R.error.max()),prefix_future_mutation=True,source_sha=sha(r/"dot_v2_usdcny_fix_spot_official_20270102"/"daily_usdcny.csv"),older_proxy_not_actual=True,phase_count=5);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
