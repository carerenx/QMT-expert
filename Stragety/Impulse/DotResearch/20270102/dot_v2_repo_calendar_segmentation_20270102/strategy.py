"""Study488: unexpected segmented funding stress outside predictable calendar turns."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("joint","raw_joint","calendar_only","ex_quarter","lagged","local","passive")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def market(V):
 v=V.copy().sort_values("date").set_index("date");assert v.index.is_unique
 before=v.index<"2017-05-31";v.loc[before,["fr_fdr_007","unsecured_secured_007","FDR007"]]=np.nan
 broad=v.fr_fdr_007.mask(v.FR_possible_fallback_007|v.FDR_possible_fallback_007)
 unsecured=v.unsecured_secured_007.mask(v.FDR_possible_fallback_007)
 for k,s in (("broad",broad),("unsecured",unsecured)):
  v[k+"_smooth"]=s.rolling(5,min_periods=3).median();v[k+"_threshold"]=v[k+"_smooth"].shift(1).rolling(60,min_periods=50).quantile(.8)
  v[k+"_high"]=v[k+"_smooth"]>v[k+"_threshold"]
 v["valid"]=v[["broad_smooth","unsecured_smooth","broad_threshold","unsecured_threshold"]].notna().all(axis=1)
 v["bank_high"]=v.FDR007.rolling(5).mean()>v.FDR007.rolling(20).mean()
 v["state"]=np.select([v.broad_high&v.unsecured_high,v.broad_high, v.unsecured_high],["joint_stress","broad_market_stress","unsecured_stress"],default="normal")
 dt=pd.to_datetime(v.index)
 v["turn_month"]=(dt.day>=25)|(dt.day<=5)
 v["turn_quarter"]=((dt.month%3==0)&(dt.day>=25))|((dt.month%3==1)&(dt.day<=5))
 joint=v.state.eq("joint_stress")
 v.loc[joint&v.turn_month,"state"]="joint_calendar"
 v.loc[joint&~v.turn_month,"state"]="joint_off_calendar"
 v.loc[~v.valid,"state"]="unknown"
 return v
def features(v,adj):
 F=v.reindex(adj.index).copy();assert F.valid.notna().all()
 F["local_trend"]=np.log(adj[["510300","510500"]]/adj[["510300","510500"]].shift(60)).mean(axis=1)>0
 return F
def plan(F,code,off,p):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=F.index)
 active=valid&F.state.ne("joint_off_calendar")
 if p=="raw_joint":active=valid&~F.state.isin(["joint_calendar","joint_off_calendar"])
 elif p=="calendar_only":active=valid&~F.turn_month
 elif p=="ex_quarter":active=valid&(~F.state.isin(["joint_calendar","joint_off_calendar"])|F.turn_quarter)
 elif p=="lagged":
  old=active.copy();active=old.shift(5,fill_value=False);active.iloc[:first+5]=old.iloc[:first+5]
 elif p=="local":active=valid&F.local_trend
 elif p=="passive":active=valid
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index),set(range(first,len(F)-1,5))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_repo_official_daily_20270102"/"joint_funding.csv";V=pd.read_csv(src);assert len(V)==3242
 v=market(V);cut=V.index[V.date=="2023-01-03"][0];pd.testing.assert_frame_equal(v.iloc[:cut],market(V.iloc[:cut]))
 t=V.copy();t.loc[cut:,["fr_fdr_007","unsecured_secured_007","FDR007"]]=100;pd.testing.assert_frame_equal(v.iloc[:cut],market(t).iloc[:cut])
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
       for win,start in [("all",None),("later","2018-01-01" if source=="old_proxy" else "2024-01-01")]:
        g=a if start is None else a[a.date>=start];S.append(dict(**key,window=win,**base.stats(g,cap)))
       k0=(off,code,cap,p)
       if source=="recent_actual":actual[k0]=paths[p]
       if source=="recent_proxy":
        aa=actual[k0];assert aa.index.equals(paths[p].index);CAL.append(dict(**key,actual_net=np.prod(1+aa)-1,proxy_net=np.prod(1+paths[p])-1,day_corr=aa.corr(paths[p])))
      for p in pols[1:]:
       aa=paths["joint"];bb=paths[p];assert aa.index.equals(bb.index)
       for win,start in [("all",None),("later","2018-01-01" if source=="old_proxy" else "2024-01-01")]:
        mask=np.ones(len(aa),bool) if start is None else aa.index>=start;K.append(dict(source=source,offset=off,code=code,capital=cap,slip=slip,window=win,control=p,**z.pair(aa[mask],bb[mask])))
 R=pd.concat(R,ignore_index=True);B=pd.concat(B,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D);CAL=pd.DataFrame(CAL);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all()
 for (src,code,cap,slip,win,p),g in S.groupby(["source","code","capital","slip","window","policy"]):
  T.append(dict(kind="absolute",source=src,code=code,capital=cap,slip=slip,window=win,policy=p,median=g.net.median(),best=g.net.max(),worst=g.net.min(),dd=g.dd.median(),active=g.active.median()))
 for (src,code,cap,slip,win,p),g in K.groupby(["source","code","capital","slip","window","control"]):
  T.append(dict(kind="relative",source=src,code=code,capital=cap,slip=slip,window=win,policy=p,median=g.log_alpha.median(),best=g.log_alpha.max(),worst=g.log_alpha.min(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,a in [("daily",R),("orders",B),("summary",S),("paired",K),("decisions",D),("proxy_calibration",CAL),("phase_summary",T)]:a.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(B),maxerr=float(R.error.max()),prefix_future_mutation=True,source_sha=sha(r/"dot_v2_repo_official_daily_20270102"/"joint_funding.csv"),older_proxy_not_actual=True,phase_count=5);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

