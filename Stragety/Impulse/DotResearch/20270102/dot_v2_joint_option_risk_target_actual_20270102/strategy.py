"""Study546 actual joint portfolio vol-target strategy, no orders outside offline simulation."""
from pathlib import Path
import argparse,importlib.util,inspect,json
import numpy as np,pandas as pd
from itertools import combinations
PRODUCT={"IO":"510300","HO":"510050","MO":"159845"}
P=("blend","direct_ewma","ewma","atm","settle","direct_close60","static75_hold","equal_hold","oracle_hold")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def plans(B,common):
 W=pd.DataFrame(index=B.index)
 for p in P[:6]:W[p]=(.20/B[p]).clip(.25,1.)
 W["static75_hold"]=.75;W["equal_hold"]=1.
 W["valid"]=W.notna().all(axis=1);W["common"]=common;W["corr"]=B.blend
 return W
def targets(F,p):
 w=F[p].to_numpy(float);return np.c_[w/2,w/2]
def stats(v,cap):
 ret=v.ret;nav=(1+ret).cumprod();sd=ret.std()*np.sqrt(244)
 return dict(net=nav.iloc[-1]-1,annual=nav.iloc[-1]**(244/len(v))-1,vol=sd,target_error=abs(sd-.20),dd=(nav/nav.cummax()-1).min(),sharpe=ret.mean()/ret.std()*np.sqrt(244),fees=v.fees.sum()/cap,turnover=v.gross_turn.sum()/cap,mean_equity=(v.w300+v.w500).mean(),triggers=int(v.trigger.sum()))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 base=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py");src=module(r/"dot_v2_option_blend_risk_target_actual_20270102"/"strategy.py");joint=module(r/"dot_v2_joint_option_risk_forecast_20270102"/"strategy.py");eng=module(r/"dot_v2_equity_common_risk_budget_init_repair_20270102"/"strategy.py")
 f,d,h1,h2=base.read(r);ss=src.actual_sources(r,o);F={p:base.feat(a,f,p) for p,a in d.items()}
 source=inspect.getsource(eng.simulate);a0="abs(desired0.sum()-1)<1e-12";a1="0.25-1e-12<=desired0.sum()<=1+1e-12"
 b0="np.max(abs(w-desired0))>BAND";b1="(np.max(abs(w-desired0))>BAND or abs(w.sum()-desired0.sum())>BAND)"
 assert source.count(a0)==1 and source.count(b0)==1;source=source.replace(a0,a1).replace(b0,b1)
 (o/"engine_513_risk_target.py.txt").write_text(source,encoding="utf8")
 ns=dict(eng.__dict__);ns["targets"]=targets;exec(compile(source,"engine_513_risk_target","exec"),ns)
 R=[];O=[];D=[];S=[];K=[];AUD=[]
 for pa,pb in combinations(("IO","HO","MO"),2):
  pair=pa+"_"+pb;codes=(PRODUCT[pa],PRODUCT[pb]);ns["CODES"]=codes
  _,Z,_,common=joint.gen(d[pa],d[pb],F[pa],F[pb])
  start=Z.index[np.flatnonzero(common&Z.notna().all(axis=1))[0]]
  idx=ss[pa][0].index.intersection(ss[pb][0].index);idx=idx[idx>=start];assert len(idx)>900
  X=plans(Z.loc[idx],common.loc[idx]);assert X.valid.all()
  cut=500;z2=Z.loc[idx].copy();z2.iloc[cut:]*=3;pd.testing.assert_frame_equal(X.iloc[:cut],plans(z2,common.loc[idx]).iloc[:cut])
  A=pd.DataFrame({c:ss[p][1].loc[idx] for p,c in zip((pa,pb),codes)},index=idx)
  cl=pd.DataFrame({c:ss[p][0].loc[idx] for p,c in zip((pa,pb),codes)},index=idx)
  B={};Q={};ac={}
  for p,c in zip((pa,pb),codes):
   x=ss[p];ix=x[0].index.get_indexer(idx);assert (ix>=0).all();B[c]=x[2][ix];Q[c]=x[4][ix];ac[c]=x[3]
  AUD.append(dict(pair=pair,code_a=codes[0],code_b=codes[1],days=len(idx),joint_strict=int((Q[codes[0]]&Q[codes[1]]).sum()),both_iv=int(X.common.sum()),first=idx[0],last=idx[-1]))
  for off in range(20):
   for cap in (30000,50000):
    for stress in (.0015,.003):
     ns["fee"]=lambda n,p:max(5.,n*p*.0003)+n*p*stress;paths={}
     for p in P:
      if p=="oracle_hold":X[p]=float(np.clip(expo,.25,1))
      v,b,dec=ns["simulate"](A,X,None,cl,B,Q,ac,off,cap,stress,p)
      if p=="blend":expo=(v.w300+v.w500).mean()
      key=dict(pair=pair,code_a=codes[0],code_b=codes[1],offset=off,capital=cap,stress=stress,policy=p);paths[p]=v.set_index("date").ret
      for obj in (v,b,dec):
       for k,z in key.items():obj[k]=z
      R.append(v);O.append(b);D.append(dec)
      for win,m in [("all",np.ones(len(v),bool)),("early",v.date<"2024-01-01"),("late",v.date>="2024-01-01")]:
       S.append(dict(**key,window=win,**stats(v[m],cap)))
     for p in P[1:]:
      aa,bb=paths["blend"],paths[p]
      for win,m in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:
       K.append(dict(pair=pair,offset=off,capital=cap,stress=stress,window=win,control=p,**src.pair(aa[m],bb[m])))
  print(pair,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);AUD=pd.DataFrame(AUD)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side>0].qty%100==0).all()
 R=R.rename(columns={"qty300":"qty_a","qty500":"qty_b","w300":"w_a","w500":"w_b"});D=D.rename(columns={"prior300":"prior_a","prior500":"prior_b","desired300":"desired_a","corr":"blended_portfolio_forecast","common_state":"both_iv_present"})
 for n,z in [("daily",R),("orders",O),("decisions",D),("summary",S),("paired",K),("source_pairs",AUD)]:z.to_csv(o/(n+".csv"),index=False)
 T=S.groupby(["pair","capital","stress","window","policy"])[["net","annual","vol","target_error","dd","sharpe","fees","turnover","mean_equity","triggers"]].median().reset_index();T.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),actual_5min=True,prefix_mutation=True,feature_sha=h1,index_sha=h2,oracle_not_executable=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(AUD.to_string(index=False));print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
