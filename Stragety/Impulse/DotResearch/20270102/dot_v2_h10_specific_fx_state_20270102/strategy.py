"""Study471: dated H10 China-specific FX stress vs global dollar stress, all clocks."""
from pathlib import Path
import argparse,hashlib,importlib.util,inspect,json
import numpy as np,pandas as pd
CODES=("510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
POLICIES=("specific","cny_only","regional_relative","broad_only","lagged_specific","local_only","passive")
FIELDS=["cny","jpy","krw","twd","broad"]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def features(adj,V):
 V=V.copy();V["known"]=pd.to_datetime(V.known_cn_time,utc=True);V=V.sort_values(["known","archive_date","observation_date"])
 hist={};out=[];p=0;cache=None;records=list(V.itertuples())
 for i,dt in enumerate(adj.index):
  t=(pd.Timestamp(dt)+pd.Timedelta(hours=15)).tz_localize("Asia/Shanghai").tz_convert("UTC");updated=False
  while p<len(records) and records[p].known<t:
   z=records[p];hist[z.observation_date]=z;updated=True;p+=1
  if updated:
   # Latest available observation of each completed US reference week; exact four-week comparison.
   weeks={}
   for date,z in sorted(hist.items()):
    val=np.array([getattr(z,k) for k in FIELDS],float)
    if np.isfinite(val).all() and (val>0).all():
     w=pd.Timestamp(date).to_period("W-FRI");weeks[w]=(date,val,z.known)
   cache=None
   if weeks:
    w=max(weeks)
    if w-4 in weeks:
     d0,cur,k0=weeks[w];d1,old,k1=weeks[w-4]
     delta=np.log(cur/old);cny=float(delta[0]);rel=float(delta[0]-np.mean(delta[1:4]));broad=float(delta[4])
     specific=(cny>0 and rel>0);common=(cny>0 and broad>0 and not specific);state="china_specific" if specific else "global_dollar" if common else "appreciation" if cny<=0 else "mixed"
     assert k0<t and k1<t and d1<d0
     cache=dict(state=state,cny=cny,relative=rel,broad=broad,latest_obs=d0,prior_obs=d1,current_known=str(k0),prior_known=str(k1))
  local=bool(i>=60 and np.log(adj[["510300","510500"]].iloc[i]/adj[["510300","510500"]].iloc[i-60]).mean()>0)
  if cache is None:row=dict(state="unknown",cny=np.nan,relative=np.nan,broad=np.nan,latest_obs="",prior_obs="",current_known="",prior_known="")
  else:row=cache.copy()
  row["valid"]=cache is not None;row["local_trend"]=local;out.append(row)
 return pd.DataFrame(out,index=adj.index)
def plan(F,code,off,p):
 first=int(np.flatnonzero(F.valid)[0])+off;valid=pd.Series(np.arange(len(F))>=first,index=F.index);active=valid&F.valid&F.state.ne("china_specific")
 if p=="cny_only":active=valid&F.valid&F.cny.le(0)
 elif p=="regional_relative":active=valid&F.valid&F.relative.le(0)
 elif p=="broad_only":active=valid&F.valid&F.broad.le(0)
 elif p=="lagged_specific":
  old=active.copy();active=old.shift(20,fill_value=False);active.iloc[:first+20]=old.iloc[:first+20]
 elif p=="local_only":active=valid&F.local_trend
 elif p=="passive":active=valid
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=np.where(active,code,""),valid=valid),index=F.index)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_h10_currency_vintage_20270102"/"daily_release_vintage.csv";V=pd.read_csv(src);assert len(V)==1905
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_cross_instrument_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);(o/"base_source_recovery_proof.json").write_bytes((o/"source_recovery_proof.json").read_bytes())
 c,b,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;acts["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("159915",):').replace('["sh"+c]','["sz"+c]');exec(compile(repair,"verified_growth_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 F=features(adj,V);cut=900;pd.testing.assert_frame_equal(F.iloc[:cut],features(adj.iloc[:cut],V));V2=V.copy();V2.loc[V2.release_date>adj.index[cut],"cny"]=100;pd.testing.assert_frame_equal(F.iloc[:cut],features(adj.iloc[:cut],V2));F.to_csv(o/"state_calendar.csv",index_label="date")
 R=[];O=[];S=[];K=[];D=[];T=[]
 for off in range(20):
  for code in CODES:
   W={p:plan(F,code,off,p) for p in POLICIES};first=int(np.flatnonzero(W["specific"].valid)[0])
   for p in POLICIES:pd.testing.assert_frame_equal(W[p].iloc[:cut],plan(F.iloc[:cut],code,off,p))
   for i in range(first,len(F)-1,20):D.append(dict(offset=off,code=code,date=F.index[i],state=F.state.iloc[i],**{p:W[p].state_target.iloc[i] for p in POLICIES}))
   for cap in (30000,50000):
    vals={}
    for p in POLICIES:
     v,b=x.execute(cl,W[p],bars,acts,q,cap,True,step=20);key=dict(offset=off,code=code,capital=cap,policy=p);vals[p]=v.set_index("date").ret
     for k,j in key.items():v[k]=j;b[k]=j
     R.append(v);O.append(b)
     for period,g in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**key,period=period,**m.stats(g),fees=g.fees.sum()/cap,active=(g.qty>0).mean()))
    for p in POLICIES[1:]:
     aa=vals["specific"];bb=vals[p];assert aa.index.equals(bb.index)
     for period,mask in [("all",np.ones(len(aa),bool)),("pre2024",aa.index<"2024-01-01"),("2024+",aa.index>="2024-01-01"),("2026",aa.index>="2026-01-01")]:
      K.append(dict(offset=off,code=code,capital=cap,period=period,control=p,**z.pair(aa[mask],bb[mask])))
 A=pd.concat(R,ignore_index=True);B=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D)
 assert len(R)==840 and (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and A.error.max()<1e-6
 for (code,cap,per,p),g in S.groupby(["code","capital","period","policy"]):T.append(dict(kind="absolute",code=code,capital=cap,period=per,policy=p,median=g.net.median(),worst=g.net.min(),best=g.net.max(),median_dd=g.dd.median(),active=g.active.median()))
 for (code,cap,per,p),g in K.groupby(["code","capital","period","control"]):T.append(dict(kind="relative",code=code,capital=cap,period=per,policy=p,median=g.log_alpha.median(),worst=g.log_alpha.min(),best=g.log_alpha.max(),positive=int((g.log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),trim_positive=int((g.trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",A),("orders",B),("summary",S),("paired",K),("decisions",D),("phase_summary",T)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),daily=len(A),fills=len(B),states=F.state.value_counts().to_dict(),source_sha=sha(src),maxerr=float(A.error.max()),prefix_future_test=True,all20_phases=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&T.period.isin(["all","2024+"])].round(4).to_string(index=False))
if __name__=="__main__":main()
