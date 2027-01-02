"""Study544: actual equity-only 300/1000 risk-parity style strategy using option blend."""
from pathlib import Path
import argparse,importlib.util,inspect,json
import numpy as np,pandas as pd
CODES=("510300","159845")
P=("blend","ewma","close60","atm","settle","inverse","equal_band","equal_hold","large75_hold","small75_hold","large_hold","small_hold","oracle_hold")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def signals(idx,F):
 X=pd.DataFrame(index=idx)
 for p,v in [("blend","blend_close"),("ewma","ewma"),("close60","close60"),("atm","atm_close"),("settle","blend_settle")]:
  a=F["IO"][v].fillna(F["IO"].ewma).loc[idx];b=F["MO"][v].fillna(F["MO"].ewma).loc[idx]
  # Risk parity by forecast standalone vol (equal marginal risk contribution for two assets ignoring costs).
  X[p]=(b/(a+b)).clip(.25,.75)
 X["inverse"]=1-X.blend;X["equal_band"]=X["equal_hold"]=.5;X["large75_hold"]=.75;X["small75_hold"]=.25
 X["large_hold"]=1.;X["small_hold"]=0.
 X["valid"]=X.notna().all(axis=1);X["common"]=F["IO"].atm_close.loc[idx].notna()&F["MO"].atm_close.loc[idx].notna();X["corr"]=F["MO"].ewma.loc[idx]
 return X
def targets(F,p):
 w=F[p].to_numpy(float);return np.c_[w,1-w]
def stats(v,cap):
 ret=v.ret;nav=(1+ret).cumprod();sd=ret.std()*np.sqrt(244)
 return dict(net=nav.iloc[-1]-1,annual=nav.iloc[-1]**(244/len(v))-1,vol=sd,dd=(nav/nav.cummax()-1).min(),sharpe=ret.mean()/ret.std()*np.sqrt(244),fees=v.fees.sum()/cap,turnover=v.gross_turn.sum()/cap,mean300=v.w300.mean(),mean1000=v.w500.mean(),mean_equity=(v.w300+v.w500).mean(),triggers=int(v.trigger.sum()))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 base=module(r/"dot_v2_option_implied_risk_forecast_20270102"/"strategy.py");src=module(r/"dot_v2_option_blend_risk_target_actual_20270102"/"strategy.py");eng=module(r/"dot_v2_equity_common_risk_budget_init_repair_20270102"/"strategy.py")
 f,d,h1,h2=base.read(r);ss=src.actual_sources(r,o);F={p:base.feat(d[p],f,p) for p in ("IO","MO")}
 start=max(x.index[np.flatnonzero(x[["atm_close","ewma"]].notna().all(axis=1))[0]] for x in F.values())
 idx=ss["IO"][0].index.intersection(ss["MO"][0].index);idx=idx[idx>=start];assert len(idx)>900
 A=pd.DataFrame({c:ss[p][1].loc[idx] for p,c in (("IO",CODES[0]),("MO",CODES[1]))},index=idx)
 cl=pd.DataFrame({c:ss[p][0].loc[idx] for p,c in (("IO",CODES[0]),("MO",CODES[1]))},index=idx)
 B={};Q={};ac={}
 for p,c in (("IO",CODES[0]),("MO",CODES[1])):
  x=ss[p];ix=x[0].index.get_indexer(idx);assert (ix>=0).all();B[c]=x[2][ix];Q[c]=x[4][ix];ac[c]=x[3]
 X=signals(idx,F);assert X.valid.all()
 cut=500;F2={k:v.copy() for k,v in F.items()}
 for k,v in F2.items():v.loc[v.index>=idx[cut]]*=5
 pd.testing.assert_frame_equal(X.iloc[:cut],signals(idx,F2).iloc[:cut])
 # Exact engine 513, only single-asset initial fill completion adapted to target positive weights.
 source=inspect.getsource(eng.simulate);old="if not initialized and (qty>0).all():initialized=True"
 assert source.count(old)==1;source=source.replace(old,"if not initialized and desired is not None and (qty[desired>0]>0).all():initialized=True")
 (o/"engine_513_actual.py.txt").write_text(source,encoding="utf8")
 ns=dict(eng.__dict__);ns["CODES"]=CODES;ns["targets"]=targets;exec(compile(source,"engine_513_single_control_initialization","exec"),ns)
 R=[];O=[];D=[];S=[];K=[]
 for off in range(20):
  for cap in (30000,50000):
   for stress in (.0015,.003):
    ns["fee"]=lambda n,p:max(5.,n*p*.0003)+n*p*stress
    paths={}
    for p in P:
     if p=="oracle_hold":X[p]=float(np.clip(expo,.25,.75))
     v,b,dec=ns["simulate"](A,X,None,cl,B,Q,ac,off,cap,stress,p)
     if p=="blend":expo=(v.w300/(v.w300+v.w500).replace(0,np.nan)).mean()
     key=dict(offset=off,capital=cap,stress=stress,policy=p);paths[p]=v.set_index("date").ret
     for obj in (v,b,dec):
      for k,z in key.items():obj[k]=z
     R.append(v);O.append(b);D.append(dec)
     for win,m in [("all",np.ones(len(v),bool)),("early",v.date<"2024-01-01"),("late",v.date>="2024-01-01")]:
      S.append(dict(**key,window=win,**stats(v[m],cap)))
    for p in P[1:]:
     aa,bb=paths["blend"],paths[p]
     for win,m in [("all",np.ones(len(aa),bool)),("early",aa.index<"2024-01-01"),("late",aa.index>="2024-01-01")]:
      K.append(dict(offset=off,capital=cap,stress=stress,window=win,control=p,**src.pair(aa[m],bb[m])))
  print("phase",off,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);D=pd.concat(D,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K)
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side>0].qty%100==0).all()
 # 513 internal qty500/w500 names refer to second asset, now CSI1000; explicit output names.
 R=R.rename(columns={"qty500":"qty1000","w500":"w1000"});D=D.rename(columns={"prior500":"prior1000","corr":"index1000_ewma","common_state":"both_iv_present"})
 for n,z in [("daily",R),("orders",O),("decisions",D),("summary",S),("paired",K)]:z.to_csv(o/(n+".csv"),index=False)
 T=S.groupby(["capital","stress","window","policy"])[["net","annual","vol","dd","sharpe","fees","turnover","mean300","mean1000","mean_equity","triggers"]].median().reset_index();T.to_csv(o/"phase_summary.csv",index=False)
 proof=dict(days=len(idx),joint_strict=int((Q[CODES[0]]&Q[CODES[1]]).sum()),both_iv=int(X.common.sum()),first=str(idx[0]),last=str(idx[-1]),accounts=len(S[S.window=="all"]),rows=len(R),fills=len(O),maxerr=float(R.error.max()),actual_5min=True,prefix_mutation=True,feature_sha=h1,index_sha=h2,oracle_not_executable=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()
