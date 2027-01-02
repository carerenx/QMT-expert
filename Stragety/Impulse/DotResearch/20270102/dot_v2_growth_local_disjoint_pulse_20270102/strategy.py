"""Independent isolated growth ETF acute pulses outside earlier broad-study episodes."""
from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 extra=mod(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py","extra");c,z,ac,quality,au=extra.load_extra(r,"159915",L.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;act["159915"]=ac;q["159915"]=quality
 v=c.to_numpy();div=np.array([ac.get(d,(0.,1.,None))[0] for d in D]);split=np.array([ac.get(d,(0.,1.,None))[1] for d in D]);ref=(np.r_[v[0],v[:-1]]-div)/split;assert (ref>0).all();adj["159915"]=np.cumprod(v/ref);audit.append(au);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
 src=r/"dot_v2_isolated_index_pulse_state_20270102";old=pd.read_csv(src/"frozen_events.csv");old=old[old.hold>0];orig=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv")[["date","hold"]].drop_duplicates();orig["j"]=orig.date.map(di);studied=pd.concat([old[["date","j","hold"]],orig],ignore_index=True).drop_duplicates()
 blocked=np.zeros(len(D),bool)
 for e in studied.itertuples():blocked[e.j:min(len(D),e.j+e.hold+6)]=True
 broad=pd.read_csv(src/"raw_states.csv").set_index("date");rows=[];lock=-1;raw=[]
 for j,d in enumerate(D):
  b=z[j,5];ok=j>=10 and quality[j] and np.isfinite(b).all() and b[4]>0 and b[2]-.002<=b[5]/b[4]<=b[1]+.002
  if not ok:raw.append("unknown");continue
  sig=adj["159915"].iloc[j-1]*b[3]/ref[j];p0=Decimal(str(sig));mode="dip" if p0*25<Decimal(str(adj["159915"].iloc[j-10]))*24 else "jump" if p0*40>Decimal(str(adj["159915"].iloc[j-3]))*41 else "none";raw.append(mode)
  if mode=="none" or broad.loc[d,"large"]!="none" or broad.loc[d,"mid"]!="none" or j<=lock or j>=len(D)-18:continue
  hold=12 if mode=="dip" else 3;lock=j+hold+5;rows.append(dict(date=d,j=j,mode=mode,hold=hold,trigger="159915",sig=sig,overlap=bool(blocked[j:j+hold+6].any())))
 E=pd.DataFrame(rows);F=E[~E.overlap].copy();E.to_csv(o/"all_local_events.csv",index=False);F.to_csv(o/"disjoint_events.csv",index=False);pd.DataFrame(dict(date=D,raw=raw)).to_csv(o/"growth_raw_states.csv",index=False)
 print("full local",len(E),"disjoint",len(F));print(F.to_string(index=False))
 K=mod(r/"dot_v2_full_state_etf_continuous_20270102"/"execution.py","exec");R=[];O=[];S=[]
 for scope,W in [("all_local",E),("disjoint",F)]:
  for cap in (30000,50000):
   for sc in ("normal","joint"):
    for code in ("159915","510300","510500"):
     cash=float(cap);peak=cash;dd=0.;res=[]
     for e in W.itertuples():
      ev=SimpleNamespace(date=e.date,group="growth_local",mode=e.mode,trigger="159915");v,b,c0=K.replay(ev,code,cash,sc,"ETF",cl,adj,bars,act,q);assert v["settled"],(e.date,code);c0=np.asarray(c0);before=cash;cash*=1+v["ret"];assert abs(c0[-1]-cash)<1e-5
      h=np.maximum.accumulate(np.r_[peak,c0]);dd=min(dd,float((np.r_[peak,c0]/h-1).min()));peak=max(peak,float(c0.max()))
      a0=dict(date=e.date,mode=e.mode,scope=scope,code=code,capital=cap,scenario=sc,ret=cash/before-1,start_cash=before,end_cash=cash,dd_so_far=dd,fees=v["fees"],orders=v["orders"]);R.append(a0);res.append(a0)
      for x in b:x["scope"]=scope;x["initial_capital"]=cap;O.append(x)
     g=pd.DataFrame(res);S.append(dict(scope=scope,code=code,capital=cap,scenario=sc,dates=len(g),net=cash/cap-1,dd=dd,fees=g.fees.sum(),trim3=np.prod(1+np.sort(g.ret.to_numpy())[:-3])-1 if len(g)>3 else np.nan))
 P=pd.DataFrame(R);O=pd.DataFrame(O);S=pd.DataFrame(S);P.to_csv(o/"event_paths.csv",index=False);O.to_csv(o/"orders.csv",index=False);S.to_csv(o/"summary.csv",index=False)
 proof=dict(all_local=len(E),disjoint=len(F),disjoint_modes=F.mode.value_counts().to_dict() if False else F["mode"].value_counts().to_dict(),accounts=len(S),fills=len(O),all_settled=True,freeze_sha=hashlib.sha256((o/"disjoint_events.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()

