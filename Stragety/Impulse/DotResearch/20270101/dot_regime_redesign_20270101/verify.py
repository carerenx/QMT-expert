from pathlib import Path
import sys,json,math,statistics
from collections import defaultdict
import pandas as pd
import numpy as np
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=ROOT/"dot_regime_redesign_20270101";D=ROOT/"v60/data"
sys.path.insert(0,str(ROOT/"lib"));import pyarrow.parquet as pq
screen=json.loads((O/"result.json").read_text(encoding="utf-8"))
matrix=pd.read_csv(O/"mechanism_matrix_rounds.csv",dtype={"names":str,"old_names":str})
m=json.loads((O/"mechanism_matrix.json").read_text(encoding="utf-8"))
assert len(matrix)==m["paths"]
by=defaultdict(list)
for r in screen["rows"]:
    assert len(r["names"].split())==r["n"] and 3<=r["n"]<=5
    assert abs(r["net06"]-r["gross"]+.006*r["n"]/5)<1e-10
    by[r["pool"],r["period"],r["state"]].append(r)
for r in screen["summary"]:
    x=by[r["pool"],r["period"],r["state"]];assert len(x)==r["rounds"]
    if x:
        delta=[z["gross"]-z["pool_return"] for z in x]
        assert abs(statistics.mean(delta)-r["delta"])<1e-12
        if len(x)>3:assert abs(statistics.mean(sorted(delta)[:-3])-r["trim3"])<1e-12
# Cross-pool same date intersection, descriptive; no new gates or hypotheses.
matches=[]
for (st,mech),group in matrix[matrix.period=="full"].groupby(["state","mechanism"]):
    tables={p:g.set_index(["start","end"]) for p,g in group.groupby("pool")}
    if len(tables)!=3:continue
    common=tables["original"].index.intersection(tables["E"].index).intersection(tables["F"].index)
    matches.append(dict(state=st,mechanism=mech,n=len(common),
        **{p:float(t.loc[common].net06.mean()) if len(common) else None for p,t in tables.items()}))
etf=json.loads((O/"etf_style_result.json").read_text(encoding="utf-8"))
orders=pd.read_csv(O/"etf_style_orders.csv",dtype={"code":str});daily=pd.read_csv(O/"etf_style_daily.csv",dtype={"code":str}).fillna("")
rawdays=pd.DatetimeIndex(pd.read_csv(D/"calendar.csv",parse_dates=["date"]).date)
idx={str(x.date()):i for i,x in enumerate(rawdays)}
acts=pd.read_csv(D/"actions.tsv",sep="\t",dtype={"code":str});assets=["159915","510050","510300","510500"]
M={}
for c in assets:
    cols=["close","high","low","volume"]
    t=pq.ParquetFile(D/(c+".pq")).read(columns=cols)
    M[c]={k:t[k].to_numpy().reshape(-1,241) for k in cols}
    events={};ref=np.r_[M[c]["close"][0,-1],M[c]["close"][:-1,-1]].copy()
    for x in acts[acts.code==c].itertuples():
        events[idx[x.date]]=(x.cash,x.split,idx[x.payment]);ref[idx[x.date]]=(ref[idx[x.date]]-x.cash)/x.split
    M[c]["events"]=events;M[c]["ref"]=ref
states=pd.read_csv(ROOT/"dot_regime_20270101/states.csv").set_index("day")
verified=0;account_days=0
for s in etf["summary"]:
    o=orders[(orders.period==s["period"])&(orders.allowed==s["allowed"])&(orders.pressure==s["pressure"])]
    ds=daily[(daily.period==s["period"])&(daily.allowed==s["allowed"])&(daily.pressure==s["pressure"])]
    cash=50000.;holding="";shares=0;due=defaultdict(float);peak=50000.;dd=0.;fees=0.
    omap={r.day:r for r in o.itertuples()};assert len(omap)==len(o)
    for d in ds.itertuples():
        i=idx[d.day];cash+=due.pop(i,0)
        if holding and i in M[holding]["events"]:
            div,split,pay=M[holding]["events"][i]
            if div:due[pay]+=shares*div
            if split!=1:shares=int(math.floor(shares*split+1e-9))
        val=np.full(241,cash+sum(due.values()))
        if holding:val+=shares*M[holding]["close"][i]
        if d.day in omap:
            r=omap[d.day];k=r.minute;side=r.side;c=r.code;e=M[c]
            assert k==(41 if side>0 else 40)+(3 if s["pressure"] else 0)
            cap=int(min(e["volume"][i,k],e["volume"][i,k-1])*.01)
            slip=.001 if s["pressure"] else .0005
            base=e["close"][i,k] if not s["pressure"] else e["high" if side>0 else "low"][i,k]
            price=math.ceil(base*(1+slip)*1000-1e-9)/1000 if side>0 else math.floor(base*(1-slip)*1000+1e-9)/1000
            limit=min(e["ref"][i]*1.095,e["close"][i,k-1]*1.01) if side>0 else max(e["ref"][i]*.905,e["close"][i,k-1]*.99)
            assert 0<r.qty<=cap and abs(r.price-price)<1e-9 and abs(limit-r.limit)<1e-9
            assert (price<=limit if side>0 else price>=limit)
            fee=max(5,r.qty*price*.0003);assert abs(fee-r.fee)<1e-8
            fees+=fee
            if side>0:
                assert not holding and r.qty%100==0 and bool(states.loc[d.day,"eligible"])
                holding=c;shares=r.qty
            else:
                assert holding==c and shares>=r.qty
                shares-=r.qty
                if not shares:holding=""
            cash-=side*r.qty*price+fee
            assert abs(cash-r.cash)<1e-6 and shares==r.shares and cash>=-1e-8
            val[k:]=cash+sum(due.values())+(shares*M[holding]["close"][i,k:] if holding else 0)
            verified+=1
        peaks=np.maximum.accumulate(np.r_[peak,val])[1:];peak=float(peaks[-1]);dd=min(dd,float(np.min(val/peaks-1)))
        assert abs(cash-d.cash)<1e-6 and shares==d.shares and holding==d.code
        assert abs(sum(due.values())-d.due)<1e-6 and abs(val[-1]-d.nav)<1e-6
        account_days+=1
    assert abs(val[-1]-s["final"])<1e-6 and abs(dd-s["dd"])<1e-10 and abs(fees-s["fees"])<1e-6
proof=dict(stock_paths=len(screen["rows"]),stock_summaries=len(screen["summary"]),matrix_paths=len(matrix),
           matrix_diagonal_verified=m["diagonal_verified"],matched=matches,ETF_runs=len(etf["summary"]),ETF_orders=verified,ETF_account_days=account_days)
(O/"verification.json").write_text(json.dumps(proof,indent=2,allow_nan=False),encoding="utf-8")
print("verified",proof["stock_paths"],proof["stock_summaries"],proof["matrix_paths"],proof["ETF_runs"],verified,account_days)
print("matched",sorted(matches,key=lambda x:x["n"],reverse=True)[:8])

