"""Ring-fenced actual historical flight-state equity ETF sleeve plus native
pulse benchmark. Offline portfolio comparison; native fixed105 provenance
risk remains, combined daily drawdown not exact intraday."""
import argparse,importlib.util,hashlib,json
from pathlib import Path
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def metrics(v,initial):
    z=np.r_[initial,v];r=z[1:]/z[:-1]-1
    return dict(days=len(v),net=z[-1]/initial-1,annual=(z[-1]/initial)**(252/len(v))-1,dd=float((z/np.maximum.accumulate(z)-1).min()),vol=float(r.std(ddof=1)*np.sqrt(252)))
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");p.add_argument("--flight",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_cross_asset_flight_state_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
 m=mod(a.loader,"base");f=mod(a.flight,"flight");close,adj,bars,act,q,audit=m.load(a.root);d=f.adjusted_defensive(a.root).reindex(adj.index)
 native=a.root/"dot_native_jump_threshold_actual_reference_tax_20270102"
 n3=pd.read_csv(native/"30000_base"/"daily.csv").set_index("day").nav;n5=pd.read_csv(native/"50000_base"/"daily.csv").set_index("day").nav
 assert n3.index.equals(n5.index) and len(n3)==1353
 start=n3.index[0];end=n3.index[-1];i=adj.index.get_loc(start);prior=adj.index[i-1]
 manifest={str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in [native/"30000_base"/"daily.csv",native/"50000_base"/"daily.csv"]}
 (a.out/"inputs.json").write_text(json.dumps(manifest,indent=2))
 curves=[];orders=[];stats=[];paired=[]
 for pressure in (False,True):
    result={"native5w":n5,"native3w_cash2w":n3+20000}
    for code in ("510300","510500"):
     for scope in ("flight","all","passive"):
        if scope=="passive":
            sig=pd.DataFrame(dict(state="passive",state_target=code,base_target="",trend_target="",valid=adj.index>=prior),index=adj.index)
        else:
            sig,events=f.plan(adj,d,scope,code)
            sig["valid"]=sig.index>=prior
            sig.loc[sig.index<prior,"state_target"]=""
            # Start fresh; no pre-window signal episode carried into initial capital.
            future=events[(events.date>=prior)&events.entered]
            if len(future):sig.loc[sig.index<future.date.min(),"state_target"]=""
            else:sig["state_target"]=""
        r,o=m.simulate(close,sig,bars,act,q,20000,"state",pressure,step=1)
        sleeve=r.set_index("date").nav.reindex(n3.index);assert sleeve.notna().all()
        name=scope+code;result[name]=n3+sleeve;o=o[o.date<=end].copy();o["pressure"]=pressure;o["arm"]=name;orders.append(o)
        for date,val in sleeve.items():curves.append(dict(date=date,pressure=pressure,arm=name,sleeve_nav=val,portfolio_nav=result[name].loc[date],native_nav=n3.loc[date]))
    for name,x in result.items():
        for pe,v in [("all",x),("pre2024",x[x.index<"2024-01-01"]),("2024+",x[x.index>="2024-01-01"])]:
            previous=50000 if pe!="2024+" else x[x.index<"2024-01-01"].iloc[-1]
            stats.append(dict(pressure=pressure,arm=name,period=pe,**metrics(v.to_numpy(),previous)))
    rets=pd.DataFrame(result).pct_change();rets.iloc[0]=pd.DataFrame(result).iloc[0]/50000-1
    for name in result:
     if name in ("native5w","native3w_cash2w"):continue
     for ctrl in ("native5w","native3w_cash2w"):
      for pe,v in [("all",rets),("2024+",rets[rets.index>="2024-01-01"])]:
       z=(np.log1p(v[name])-np.log1p(v[ctrl])).to_numpy();n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/60))))[:,:,None]+np.arange(60))%n).reshape(5000,-1)[:,:n];b=z[ix].sum(1)
       paired.append(dict(pressure=pressure,arm=name,control=ctrl,period=pe,days=n,log_alpha=z.sum(),lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 S=pd.DataFrame(stats);S.to_csv(a.out/"summary.csv",index=False);pd.DataFrame(paired).to_csv(a.out/"paired.csv",index=False);pd.DataFrame(curves).to_csv(a.out/"curves.csv",index=False);pd.concat(orders).to_csv(a.out/"orders.csv",index=False)
 print(S[(S.pressure)&(S.period.isin(["all","2024+"]))].round(4).to_string(index=False))
 print("aligned sessions",len(n3),"start",start,"end",end)
if __name__=="__main__":main()

