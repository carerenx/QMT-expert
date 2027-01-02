"""Transfer frozen cross-asset state onto pre-existing stock pulse dates.
A binary trade/cash gate at 10am uses only previous close. Reset-event
paths are actual-bar historical simulations already produced; no new alpha
claim or continuous account, no broker.
"""
import argparse,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
def mod(path):
 s=importlib.util.spec_from_file_location("flight",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def states(defensive):
    r=defensive.pct_change(5).shift(1)
    state=pd.Series(np.select([(r>0).all(axis=1),(r<0).all(axis=1)],["flight","squeeze"],default="mixed"),index=r.index)
    state.loc[~r.notna().all(axis=1)]="unavailable"
    return state
def should_enter(mode,state,policy):
    if mode!="dip":return True
    if policy=="all":return True
    if state=="unavailable":return False
    if policy=="flight_only":return state=="flight"
    if policy=="not_squeeze":return state!="squeeze"
    raise ValueError(policy)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--flight",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_cross_asset_flight_state_strategy_20270102"/"strategy.py");a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 m=mod(a.flight);d=m.adjusted_defensive(a.root);S=states(d)
 # Future mutation / prefix invariance including today's defensive close.
 pd.testing.assert_series_equal(S.iloc[:1000],states(d.iloc[:1000]))
 h=d.copy();h.iloc[1000:]*=100;pd.testing.assert_series_equal(S.iloc[:1001],states(h).iloc[:1001])
 original=pd.read_csv(a.root/"dot_original_pool_exclusion_full_reset_sensitivity_20270102"/"calendar_pairs.csv")
 X=pd.read_csv(a.root/"dot_historical_constituent_true_5m_execution_20270102"/"paired_index.csv")
 paths=[]
 for x in original.itertuples():
    for name,value,risk in [("fixed105",x.ret,x.marked_dd),("restored108_sensitivity",x.candidate_ret,x.candidate_dd)]:
        paths.append(dict(source=name,date=x.date,mode=x.mode,capital=x.capital,scenario=x.scenario,cohort=x.cohort,fresh=x.monotone,ret=value,dd=risk))
 for x in X.itertuples():
    paths.append(dict(source="dynamic_state_pool",date=x.date,mode=x.mode,capital=x.capital,scenario=x.scenario,cohort=x.cohort,fresh=x.fresh,ret=x.state,dd=x.state_dd))
 P=pd.DataFrame(paths);P["state"]=P.date.map(S);assert P.state.notna().all()
 P.to_csv(a.out/"classified_paths.csv",index=False)
 out=[];gates=[]
 for k,g in P.groupby(["source","capital","scenario"]):
    for period,v in [("all",g),("fresh",g[g.fresh]),("2024+",g[g.date>="2024-01-01"])]:
      dip=v[v["mode"]=="dip"].copy()
      if not len(dip):continue
      for st,w in dip.groupby("state"):
        z=w.ret.to_numpy();n=len(z)
        out.append(dict(source=k[0],capital=k[1],scenario=k[2],period=period,state=st,n=n,mean=z.mean(),dd=w.dd.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan))
      for policy in ("flight_only","not_squeeze"):
        q=v.sort_values("date").copy();q["enter"]=[should_enter(x.mode,x.state,policy) for x in q.itertuples()]
        r=q.ret.to_numpy();p=q.enter.to_numpy();z=r*p-r;n=len(z)
        dipmask=q["mode"].eq("dip").to_numpy();exposure=p[dipmask].mean()
        # Exposure-matched fractional comparator is diagnostic only, does not
        # count as new integer-lot execution. Binary gate actual unchanged
        # reset path or cash, no resizing.
        control=np.where(dipmask,r*exposure,r);delta=r*p-control
        rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=delta[ix].mean(1)
        gates.append(dict(source=k[0],capital=k[1],scenario=k[2],period=period,policy=policy,n=n,dips=int(dipmask.sum()),dip_exposure=exposure,base=r.mean(),gated=(r*p).mean(),delta=z.mean(),matched=control.mean(),alpha_matched=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 A=pd.DataFrame(out);B=pd.DataFrame(gates);A.to_csv(a.out/"state_summary.csv",index=False);B.to_csv(a.out/"gate_summary.csv",index=False)
 print(A[(A.capital==50000)&(A.scenario=="joint")&(A.period=="all")].round(5).to_string(index=False))
 print(B[(B.capital==50000)&(B.scenario=="joint")&(B.period=="all")].round(5).to_string(index=False))
 print("classified paths",len(P),"states",P.groupby("source").date.nunique().to_dict())
if __name__=="__main__":main()


