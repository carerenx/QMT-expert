"""Study361 cross-instrument shock/repair replication on 510210 and 159915,
same ex-ante signal dates, no fresh-time claim; offline only."""
from pathlib import Path
import argparse, importlib.util,hashlib,json,sys
import numpy as np,pandas as pd

def mod(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def load_extra(root,code,grid):
    sys.path.insert(0,str(root/"lib"))
    import pyarrow.parquet as pq
    src=root/"dot_etf_expansion_20270102";late=root/"dot_etf_new_time_20270102";bars=root/"dot_baostock_5m_etf_full_20270102"
    prefix="sz" if code.startswith("15") else "sh"
    p=src/(code+".parquet")
    v=pq.ParquetFile(p).read(columns=["timestamp","open","high","low","close","volume","turnover"]).to_pandas()
    v=v[(v.timestamp>="2020-01-01")&(v.timestamp<"2026-08-07")].copy()
    v["date"]=v.timestamp.dt.strftime("%Y-%m-%d");m=v.timestamp.dt.hour*60+v.timestamp.dt.minute
    v["tick"]=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5)
    old=v.groupby(["date","tick"]).agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("turnover","sum")).reset_index()
    t=pd.read_csv(bars/(prefix+"."+code+"_local.csv"),dtype={"time":str});t=t[t.date>="2026-08-07"].copy()
    t["tick"]=t.time.str[8:10].astype(int)*60+t.time.str[10:12].astype(int)
    q=pd.concat([old,t[old.columns]]).sort_values(["date","tick"]);assert q.groupby("date").size().eq(48).all()
    assert np.array_equal(q.tick.to_numpy().reshape(-1,48),np.tile(grid,(len(q)//48,1)))
    z=q[["open","high","low","close","volume","amount"]].to_numpy(float).reshape(-1,48,6)
    daily=old.groupby("date").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("amount","sum"))
    s=(late/(code+"_tx.json")).read_text(encoding="utf8");j=json.loads(s[s.index("{"):].rstrip(";\r\n "))["data"][prefix+code]["day"]
    ind=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in j],columns=["date","open","close","high","low","vol_lot","amount"]).set_index("date")
    overlap=daily.join(ind,lsuffix="_old",rsuffix="_new",how="inner");match=(abs(overlap.close_old-overlap.close_new)<=.0011).mean()
    assert match>=.995,(code,match)
    ext=ind.loc[ind.index>daily.index[-1]].copy();ext["volume"]=ext.vol_lot*100
    daily=pd.concat([daily,ext[daily.columns]]);assert daily.index.tolist()==q.date.drop_duplicates().tolist()
    ac=pd.read_csv(src/"actions_effective.csv",dtype={"code":str});ap=pd.read_csv(src/"actions_parsed.csv",dtype={"code":str})
    a={}
    for r in ac[ac.code==code].itertuples():
        pay=ap[(ap.code==code)&(ap.date==r.reported)];assert len(pay)==1
        a[str(r.effective)]=(float(r.cash),float(r.split),str(pay.iloc[0].payment))
    for r in ap[(ap.code==code)&(ap.date>"2026-08-20")&(ap.date<="2026-12-31")].itertuples():
        assert r.split==1;a[str(r.date)]=(float(r.cash),1.,str(r.payment))
    close=daily.close.to_numpy()
    ce=abs(z[:,-1,3]-close);he=np.maximum(abs(z[:,:,1].max(1)-daily.high.to_numpy()),abs(z[:,:,2].min(1)-daily.low.to_numpy()))
    ve=abs(z[:,:,4].sum(1)/daily.volume.to_numpy()-1);ae=abs(z[:,:,5].sum(1)/daily.amount.to_numpy()-1)
    regular=(ce<=.0011)&(ve<=.01)&(ae<=.01);strict=regular&(he<=.0011)
    return daily.close,z,a,strict,dict(code=code,days=len(daily),regular=int(regular.sum()),strict=int(strict.sum()),independent_close_match=float(match),new_days=len(ext),minute_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),actions=len(a))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");p.add_argument("--shock",type=Path,default=Path(__file__).resolve().parent.parent/"dot_v2_standardized_shock_repair_20270102"/"strategy.py");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);m=mod(a.loader,"verified");sh=mod(a.shock,"shock")
    close,adj,bars,actions,quality,audit=m.load(a.root)
    for code in ("510210","159915"):
        c,z,ac,q,au=load_extra(a.root,code,m.GRID);assert c.index.equals(close.index)
        close[code]=c;bars[code]=z;actions[code]=ac;quality[code]=q;audit.append(au)
    pd.DataFrame(audit).to_csv(a.out/"source_audit.csv",index=False)
    rows=[];orders=[];events=[];summary=[]
    for policy in ("immediate300","repair300"):
      s,e=sh.plan(adj,policy,"all")
      for code in ("510210","159915","510300","510500"):
        z=s.copy();z["state_target"]=np.where(s.state_target.ne(""),code,"")
        for cap in (20000,30000,50000):
          for pressure in (False,True):
            r,o=m.simulate(close,z,bars,actions,quality,cap,"state",pressure,step=1)
            key=dict(policy=policy,code=code,capital=cap,pressure=pressure)
            for k,v in key.items():r[k]=v;o[k]=v
            rows.append(r);orders.append(o)
            for pe,v in [("all",r),("2024+",r[r.date>="2024-01-01"]),("late2026",r[r.date>="2026-08-07"])]:
                if len(v):summary.append(dict(**key,period=pe,**m.stats(v)))
            for i,x in e.iterrows():
              nd=e.date.iloc[i+1] if i+1<len(e) else "9999-99-99";v=r[(r.date>x.date)&(r.date<=nd)]
              if len(v):events.append(dict(**key,date=x.date,trend=x.trend,ret=float(np.prod(1+v.ret)-1),flat=bool(v.qty.iloc[-1]==0)))
    P=pd.concat(rows);O=pd.concat(orders);E=pd.DataFrame(events)
    assert (P.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
    P.to_csv(a.out/"daily.csv",index=False);O.to_csv(a.out/"orders.csv",index=False);E.to_csv(a.out/"event_returns.csv",index=False);pd.DataFrame(summary).to_csv(a.out/"summary.csv",index=False)
    S=[]
    for k,g in E[E.flat].groupby(["policy","code","capital","pressure","trend"]):
      for pe,v in [("all",g),("2024+",g[g.date>="2024-01-01"]),("late2026",g[g.date>="2026-08-07"])]:
        if not len(v):continue
        z=np.log1p(v.ret.to_numpy());n=len(z);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,size=(5000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n];b=z[ix].mean(1)
        S.append(dict(policy=k[0],code=k[1],capital=k[2],pressure=k[3],trend=k[4],period=pe,n=n,mean=v.ret.mean(),positive=(v.ret>0).mean(),trim_best3=np.sort(z)[:-3].mean() if n>3 else np.nan,lo=np.quantile(b,.025),hi=np.quantile(b,.975)))
    S=pd.DataFrame(S);S.to_csv(a.out/"event_summary.csv",index=False);print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(4).to_string(index=False))
    print("accounts",len(rows),"days",len(P),"orders",len(O),"event intervals",len(E),"not flat",int((~E.flat).sum()),flush=True)
if __name__=="__main__":main()

