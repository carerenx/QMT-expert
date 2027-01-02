"""Independent older daily-opening proxy for fixed cross-asset flight rule.
No actual 5m historical execution claimed. Calibration on identical 2020+
actual-minute events controls for proxy differences.
"""
import argparse,importlib.util,json,re
from pathlib import Path
import numpy as np,pandas as pd
def mod(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 root=a.root;out=a.out;pa=out.parent
 older=mod(pa/"dot_v2_older_independent_source_20270102"/"daily_proxy.py","older")
 flight=mod(pa/"dot_v2_cross_asset_flight_state_strategy_20270102"/"strategy.py","flight")
 base=mod(pa/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","base")
 data,adj,actions,audit=older.prepare(root,pa/"dot_v2_older_independent_source_20270102")
 # Previous source records contain no corporate actions for these funds
 # between 2017-09-01 and 2019-12-31; earlier conversion excluded.
 info=json.loads((root/"dot_cross_asset_20270102"/"sources.json").read_text(encoding="utf8"))
 checks=[]
 for x in info:
    relevant=[r for t in x["tables"] for r in t if any(re.fullmatch(r"\d{4}-\d{2}-\d{2}",a) and "2017-09-01"<=a<="2019-12-31" for a in r)]
    assert not relevant;checks.append(dict(code=x["code"],period_actions=len(relevant),source=x["action_source"],sha256=x["action_hash"]))
 pd.DataFrame(checks).to_csv(out/"action_audit.csv",index=False)
 c=["511010","511260","518880","159934"];d=pd.DataFrame({k:pd.read_csv(out/f"{k}_bs.csv").set_index("date").close for k in c});assert d.notna().all().all()
 old=adj.loc[(adj.index>="2017-09-01")&(adj.index<="2019-12-31"),["510050","510300","510500"]]
 d=d.reindex(old.index);assert d.notna().all().all() and (d>0).all().all()
 results=[];orders=[];daily=[]
 for code in ("510300","510500"):
    sig,ev=flight.plan(old,d,"all",code)
    for cap in (20000,30000,50000):
     for impact in (.0015,.003):
      r,o=older.sim(data,sig,actions,code,cap,impact)
      key=dict(code=code,capital=cap,impact=impact)
      for k,v in key.items():r[k]=v;o[k]=v
      daily.append(r);orders.append(o)
      for i,x in ev.iterrows():
        nd=ev.date.iloc[i+1] if i+1<len(ev) else "9999-99-99"
        g=r[(r.date>x.date)&(r.date<=nd)]
        if len(g):results.append(dict(**key,date=x.date,state=x.state,ret=float(np.prod(1+g.ret)-1),flat=bool(g.qty.iloc[-1]==0)))
 P=pd.concat(daily);O=pd.concat(orders);E=pd.DataFrame(results)
 assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 P.to_csv(out/"daily.csv",index=False);O.to_csv(out/"orders.csv",index=False);E.to_csv(out/"event_returns.csv",index=False)
 S=[]
 for k,g in E[E.flat].groupby(["code","capital","impact","state"]):
    z=np.log1p(g.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=z[ix].mean(1)
    S.append(dict(code=k[0],capital=k[1],impact=k[2],state=k[3],n=n,mean=g.ret.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
 S=pd.DataFrame(S);S.to_csv(out/"older_summary.csv",index=False)
 # 2020+ proxy calibration on exact same flight rule events.
 cl,adj,bars,act,quality,audit=base.load(root);defensive=flight.adjusted_defensive(root).reindex(adj.index)
 actual=pd.read_csv(pa/"dot_v2_cross_asset_flight_state_strategy_20270102"/"event_returns.csv",dtype={"code":str})
 actual=actual[(actual.scope=="all")&(actual.capital==50000)&actual.pressure&actual.flat]
 proxy=[]
 for code in ("510300","510500"):
    sig,ev=flight.plan(adj,defensive,"all",code)
    df=pd.DataFrame(dict(open=bars[code][:,0,0],close=cl[code],volume=np.where(quality[code],bars[code][:,:,4].sum(1),0)),index=cl.index)
    r,o=older.sim({code:df},sig,{code:act[code]},code,50000,.0015)
    for i,x in ev.iterrows():
     nd=ev.date.iloc[i+1] if i+1<len(ev) else "9999-99-99";v=r[(r.date>x.date)&(r.date<=nd)]
     if len(v):proxy.append(dict(code=code,date=x.date,state=x.state,proxy=float(np.prod(1+v.ret)-1)))
 Q=pd.DataFrame(proxy).merge(actual[["code","date","state","ret"]],on=["code","date","state"],validate="one_to_one").rename(columns={"ret":"actual"});assert len(Q)==92
 Q.to_csv(out/"proxy_calibration.csv",index=False)
 K=Q.groupby(["code","state"]).agg(n=("proxy","size"),proxy=("proxy","mean"),actual=("actual","mean")).reset_index();K["event_corr"]=K.code.map({c:g.proxy.corr(g.actual) for c,g in Q.groupby("code")});K.to_csv(out/"calibration_summary.csv",index=False)
 print(S[(S.capital==50000)&(S.impact==.0015)].round(5).to_string(index=False));print(K.round(5).to_string(index=False))
 print("older accounts",len(daily),"rows",len(P),"orders",len(O),"event intervals",len(E),"not flat",int((~E.flat).sum()))
if __name__=="__main__":main()

