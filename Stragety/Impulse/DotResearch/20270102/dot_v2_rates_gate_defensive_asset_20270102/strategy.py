"""Study460: risk-off defense asset vs zero-yield cash under unchanged Treasury gate.
Actual 2026 five-minute, distinct 2020-25 fractional daily-opening proxy; no strategy adoption."""
from pathlib import Path
import argparse,json,hashlib,importlib.util,inspect,math
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
BASKETS={"A":["510300","511010","518880"],"B":["510500","511260","159934"]}
POLICIES=("cash_state","bond_state","gold_state","mixed_state","equity","bond","gold")
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def plans(F):
 valid=F.valid.to_numpy();bear=F.state.eq("bear_flatten").to_numpy()&valid;active=valid&~bear
 W={}
 for p in POLICIES:
  w=np.zeros((len(F),3))
  if p.endswith("_state"):
   w[active,0]=1
   if p=="bond_state":w[bear,1]=1
   elif p=="gold_state":w[bear,2]=1
   elif p=="mixed_state":w[bear,1:]=.5
  else:w[valid,("equity","bond","gold").index(p)]=1
  assert np.all(w>=0) and np.all(w.sum(1)<=1.000001)
  W[p]=w
 assert all(np.array_equal(W[p][:,0],W["cash_state"][:,0]) for p in ("bond_state","gold_state","mixed_state"))
 return W
def proxy(D,j0,adj,op,cl,cs,W,state,valid,offset,period):
 C=adj[cs].to_numpy(float);O=(op[cs]*adj[cs]/cl[cs]).to_numpy(float);assert np.isfinite(O).all() and (O>0).all()
 start=(int(np.flatnonzero(valid)[0])+1) if period=="pre2026" else j0
 end=j0 if period=="pre2026" else len(D);begin=start+offset;qty=np.zeros(3);cash=1.;last=1.;rows=[];decision=-1;desired=None
 for j in range(start,end):
  if j>=begin and (j-begin)%20==0:
   w=W[j-1]
   if desired is None or not np.array_equal(desired,w):
    decision=j-1;desired=w.copy();values=qty*O[j];nav=cash+values.sum();turn=float(abs(nav*w-values).sum());cost=turn*.004;after=nav-cost;qty=after*w/O[j];cash=after*(1-w.sum())
  v=cash+float(qty@C[j]);ex=qty*C[j]/v;rows.append(dict(date=D[j],ret=v/last-1,nav=v,desired_equity=desired[0] if desired is not None else 0.,equity_exposure=ex[0],bond_exposure=ex[1],gold_exposure=ex[2],cash_ratio=cash/v));last=v
 return pd.DataFrame(rows)
def pair(a,b):
 v=(np.log1p(a)-np.log1p(b)).groupby(a.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];z=v[ix].sum(1)
 return dict(months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-min(3,n)].sum(),lo=np.quantile(z,.025),hi=np.quantile(z,.975))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 d=module(r/"dot_v2_cross_asset_state_defense_actual_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");y=module(r/"dot_v2_us_yield_curve_state_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py")
 D,j0,cl,op,adj,breadth,B,Q,S,acts,source=d.prepare(r);cl0,ad0,bars0,acts0,q0,_=m.load(r);x.repair_sources(r,o,cl0,bars0,q0)
 for c in ("510300","510500"):
  assert cl[c].equals(cl0[c]);B[c]=bars0[c][j0:];Q[c]=q0[c][j0:];S[c]=q0[c][j0:]
 us,_=y.risk_source(r,r/"dot_v2_us_yield_curve_state_20270102",x);F=x.features(adj,us);assert F.state.tolist()==pd.read_csv(r/"dot_v2_us_yield_curve_state_20270102"/"state_calendar.csv").state.tolist();W=plans(F);cut=1000
 for p in POLICIES:assert np.array_equal(W[p][:cut],plans(F.iloc[:cut])[p])
 global fee,bar_ok;fee=d.fee;bar_ok=d.bar_ok
 eng=inspect.getsource(d.actual).replace("(j-start)%10==0:", "(j-start)%20==0:").replace("decision=j-1;desired=W[decision].copy();pending=j+2","new=W[j-1].copy()\n      if decision<0 or not np.array_equal(new,desired):decision=j-1;desired=new;pending=j+2")
 exec(compile(eng,"actual_switch_only_no_rebalance","exec"),globals())
 R=[];O=[];L=[];P=[];K=[];U=[];T=[]
 for basket,cs in BASKETS.items():
  for off in range(20):
   for period in ("pre2026","2026_proxy"):
    paths={}
    for p in POLICIES:
     v=proxy(D,j0,adj,op,cl,cs,W[p],F.state.to_numpy(),F.valid.to_numpy(),off,period);paths[p]=v.set_index("date").ret;key=dict(basket=basket,offset=off,period=period,gate="proxy",capital=1,policy=p)
     for k,z in key.items():v[k]=z
     P.append(v);T.append(dict(**key,**d.metrics(v),equity_exposure=v.equity_exposure.mean(),bond_exposure=v.bond_exposure.mean(),gold_exposure=v.gold_exposure.mean(),cash_ratio=v.cash_ratio.mean()))
    for p in ("bond_state","gold_state","mixed_state"):
     K.append(dict(basket=basket,offset=off,period=period,gate="proxy",capital=1,policy=p,control="cash_state",**pair(paths[p],paths["cash_state"])))
    K.append(dict(basket=basket,offset=off,period=period,gate="proxy",capital=1,policy="cash_state",control="equity",**pair(paths["cash_state"],paths["equity"])))
   for gate,qual in [("regular",Q),("strict",S)]:
    for cap in (30000,50000):
     paths={}
     for p in POLICIES:
      v,b,c=actual(D,j0,cl,cs,B,qual,acts,W[p],F.state.to_numpy(),off,cap,True);paths[p]=v.set_index("date").ret;key=dict(basket=basket,offset=off,period="actual2026",gate=gate,capital=cap,policy=p)
      for obj in (v,b,c):
       for k,z in key.items():obj[k]=z
      R.append(v);O.append(b);L.append(c)
      T.append(dict(**key,**d.metrics(v),equity_exposure=v.w_equity.mean(),bond_exposure=v.w_bond.mean(),gold_exposure=v.w_gold.mean(),cash_ratio=(v.cash/v.nav).mean(),fees=v.fees.sum()/cap,turnover=v.gross_turn.sum()/cap,unfilled_days=int((v.unfilled_qty>0).sum())))
     for p in ("bond_state","gold_state","mixed_state"):
      K.append(dict(basket=basket,offset=off,period="actual2026",gate=gate,capital=cap,policy=p,control="cash_state",**pair(paths[p],paths["cash_state"])))
     K.append(dict(basket=basket,offset=off,period="actual2026",gate=gate,capital=cap,policy="cash_state",control="equity",**pair(paths["cash_state"],paths["equity"])))
 A=pd.concat(R);O=pd.concat(O);L=pd.concat(L);P=pd.concat(P);T=pd.DataFrame(T);K=pd.DataFrame(K)
 assert (A.cash>=-1e-6).all() and (L.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,z in T.groupby(["basket","period","gate","capital","policy"]):
  U.append(dict(kind="absolute",basket=key[0],period=key[1],gate=key[2],capital=key[3],policy=key[4],median=z.net.median(),worst=z.net.min(),best=z.net.max(),positive=int((z.net>0).sum()),median_dd=z.dd.median(),median_equity=z.equity_exposure.median(),median_bond=z.bond_exposure.median(),median_gold=z.gold_exposure.median(),median_cash=z.cash_ratio.median()))
 for key,z in K.groupby(["basket","period","gate","capital","policy","control"]):
  U.append(dict(kind="relative",basket=key[0],period=key[1],gate=key[2],capital=key[3],policy=key[4],control=key[5],median=z.log_alpha.median(),worst=z.log_alpha.min(),best=z.log_alpha.max(),positive=int((z.log_alpha>0).sum()),ci_positive=int((z.lo>0).sum()),trim_positive=int((z.trim3>0).sum())))
 U=pd.DataFrame(U)
 for n,v in [("actual_daily",A),("orders",O),("ledger_checks",L),("proxy_daily",P),("summary",T),("paired",K),("phase_summary",U)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(actual_accounts=len(R),actual_days=len(A),fills=len(O),maxerr=float(L.error.max()),proxy_accounts=len(P.groupby(["basket","offset","period","policy"])),proxy_days=len(P),matrix_sha=source["matrix_sha"],phase_count=20,switch_only_on_target_change=True,all_states_same_equity_target=True,prefix=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(U[(U.gate=="regular")&(U.capital==50000)|(U.period=="pre2026")].round(4).to_string(index=False))
if __name__=="__main__":main()

