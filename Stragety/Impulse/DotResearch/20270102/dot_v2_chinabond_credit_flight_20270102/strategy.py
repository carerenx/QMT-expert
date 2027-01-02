"""Study490: domestic bond market flight to quality credit spread state."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json,math
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("joint","credit_only","duration_only","bank_only","lagged","local","passive")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def market(V):
 v=V.copy().sort_values("date").set_index("date");assert v.index.is_unique
 v["credit"]=v.y5_corp_aaa-v.y5_gov
 v["bank"]=v.y5_bank_aaa-v.y5_gov
 v["credit_change"]=v.credit-v.credit.shift(20)
 v["bank_change"]=v.bank-v.bank.shift(20)
 v["gov_change"]=v.y10_gov-v.y10_gov.shift(20)
 v["valid"]=v[["credit_change","bank_change","gov_change"]].notna().all(axis=1)
 v["credit_high"]=v.credit_change>0
 v["duration_up"]=v.gov_change<0
 v["bank_high"]=v.bank_change>0
 v["state"]=np.select([v.credit_high&v.duration_up,v.credit_high,v.duration_up],["joint_stress","credit_stress","duration_rally"],default="normal")
 v.loc[~v.valid,"state"]="unknown"
 return v
def features(v,adj):
 # 17:30 domestic posting is after equity close: only strictly previous civil date eligible.
 L=pd.DataFrame({"day":pd.to_datetime(adj.index)})
 R=v.reset_index().rename(columns={"date":"source_date"});R["known_day"]=pd.to_datetime(R.source_date)
 F=pd.merge_asof(L,R,left_on="day",right_on="known_day",direction="backward",allow_exact_matches=False)
 F.index=adj.index; assert (F.known_day.dropna()<F.day[F.known_day.notna()]).all()
 F["valid"]=F.valid.fillna(False).astype(bool)&((F.day-F.known_day).dt.days<=7)
 F.loc[~F.valid,"state"]="unknown"
 for k in ("credit_high","duration_up","bank_high"):F[k]=F[k].fillna(False).astype(bool)
 F["local_trend"]=np.log(adj[["510300","510500"]]/adj[["510300","510500"]].shift(60)).mean(axis=1)>0
 return F
def plan(F,code,off,p):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=F.index)
 active=valid&F.state.ne("joint_stress")
 if p=="credit_only":active=valid&(~F.credit_high|~F.valid)
 elif p=="duration_only":active=valid&(~F.duration_up|~F.valid)
 elif p=="bank_only":active=valid&(~F.bank_high|~F.valid)
 elif p=="lagged":
  old=active.copy();active=old.shift(5,fill_value=False);active.iloc[:first+5]=old.iloc[:first+5]
 elif p=="local":active=valid&F.local_trend
 elif p=="passive":active=valid
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index),set(range(first,len(F)-1,5))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_chinabond_curve_official_20270102"/"wide_daily.csv";V=pd.read_csv(src);assert len(V)>3000
 v=market(V);cut=V.index[V.date=="2023-01-03"][0];pd.testing.assert_frame_equal(v.iloc[:cut],market(V.iloc[:cut]))
 t=V.copy();t.loc[cut:,["y5_corp_aaa","y5_bank_aaa","y5_gov","y10_gov"]]=100;pd.testing.assert_frame_equal(v.iloc[:cut],market(t).iloc[:cut])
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
 proof=dict(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(B),maxerr=float(R.error.max()),prefix_future_mutation=True,source_sha=sha(r/"dot_v2_chinabond_curve_official_20270102"/"curve_daily.csv"),older_proxy_not_actual=True,phase_count=5);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.slip==.0015)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

