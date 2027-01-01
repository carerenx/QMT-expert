from pathlib import Path
import csv,json,sys,math,statistics,hashlib
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
O=ROOT/"dot_regime_20270101";D=ROOT/"v64/data";sys.path.insert(0,str(ROOT/"lib"))
import pyarrow.parquet as pq
d=json.loads((O/"result.json").read_text(encoding="utf-8"));cross=json.loads((O/"cross_section.json").read_text(encoding="utf-8"))
def rd(name):
    with (O/name).open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
days=pd.DatetimeIndex(pd.read_csv(D/"calendar.csv",parse_dates=["date"]).date)
idx={str(x.date()):i for i,x in enumerate(days)}
raw=pq.ParquetFile(D/"510300.pq").read(columns=["close","high","low","volume"])
prices={c:raw[c].to_numpy().reshape(-1,241) for c in ("close","high","low","volume")}
acts=pd.read_csv(D/"actions.csv",dtype={"code":str});acts=acts[acts.code=="510300"]
events={idx[x.date]:(x.cash,idx[x.payment]) for x in acts.itertuples()}
state={r["day"]:r for r in rd("states.csv")}
assert len(state)==1353 and sum(r["eligible"]=="True" for r in state.values())==900
verified_orders=0;account_days=0
for s in d["summaries"]:
    key=f'{s["period"]}_{s["kind"]}_{"pressure" if s["pressure"] else "normal"}'
    orders=defaultdict(list)
    for o in rd(key+"_orders.csv"):orders[o["day"]].append(o)
    nav=rd(key+"_nav.csv")
    cash=50000.;shares=0;due=defaultdict(float);maxdd=0.;peak=cash;fee_total=0.
    for i in range(idx[s["start"]],idx[s["end"]]+1):
        day=str(days[i].date());cash+=due.pop(i,0)
        if i in events:div,pay=events[i];due[pay]+=shares*div
        assert len(orders[day])<=1
        current=orders[day][0] if orders[day] else None
        for k in range(241):
            if current and k==int(current["minute"]):
                side=int(current["side"]);q=int(current["qty"]);p=float(current["price"]);f=float(current["fee"])
                assert k==(41 if side==1 else 40)+(3 if s["pressure"] else 0)
                capacity=int(min(prices["volume"][i,k-1],prices["volume"][i,k])*.01)//100*100
                assert 0<q<=capacity and q%100==0 and abs(f-max(5,p*q*.0003))<1e-8
                slip=.001 if s["pressure"] else .0005
                base=prices["close"][i,k] if not s["pressure"] else prices["high" if side==1 else "low"][i,k]
                expected=math.ceil(base*(1+slip)*1000-1e-9)/1000 if side==1 else math.floor(base*(1-slip)*1000+1e-9)/1000
                assert abs(p-expected)<1e-9
                if side==1:assert state[day]["eligible"]=="True" and (s["kind"]=="cash_always" or state[day]["regime"]=="up")
                assert p<=float(current["limit"]) if side==1 else p>=float(current["limit"])
                shares+=side*q;cash-=side*q*p+f;fee_total+=f
                assert cash>=-1e-7 and shares>=0
                assert abs(cash-float(current["cash"]))<1e-6 and shares==int(current["shares"])
                verified_orders+=1
            val=cash+shares*prices["close"][i,k]+math.fsum(due.values())
            peak=max(peak,val);maxdd=min(maxdd,val/peak-1)
        assert abs(val-float(nav[i-idx[s["start"]]]["nav"]))<1e-6;account_days+=1
    assert abs(fee_total-s["fees"])<1e-7 and abs(val-s["final"])<1e-6 and abs(maxdd-s["maxdd"])<1e-10
    assert abs(cash-s["cash"])<1e-6 and shares==s["shares"] and abs(sum(due.values())-s["due"])<1e-6
    assert all(not shares for _ in [0])
by=defaultdict(list)
for r in cross["rows"]:by[r["period"],r["state"]].append(r)
for key,rs in by.items():
    rs=sorted(rs,key=lambda x:x["start"])
    for k,r in enumerate(rs):
        assert 1<=r["days"]<=3 and idx[r["end"]]-idx[r["start"]]==r["days"]
        assert state[r["start"]]["eligible"]=="True" and state[r["start"]]["regime"]==r["state"]
        if r["early_exit"]:assert state[r["end"]]["eligible"]=="False"
        assert len(r["names"].split())==5 and len(r["next_names"].split())==5
        assert not set(r["names"].split())&set(r["next_names"].split())
        if k:assert rs[k-1]["end"]<r["start"]
for s in cross["summary"]:
    rr=by[s["period"],s["state"]];a=[r["top"]-r[s["control"]] for r in rr]
    assert len(a)==s["rounds"] and abs(statistics.mean(a)-s["delta"])<1e-12
    assert abs(statistics.mean(sorted(a)[:-3])-s["delta_without_top3"])<1e-12
additional=[]
for period in ("full","early","late"):
    rr=by[period,"dispersion"]
    for control in ("pool_return","etf"):
        x=[r["next"]-r[control] for r in rr]
        returns=[r["next"] for r in rr]
        additional.append(dict(period=period,control=control,n=len(x),mean_next=statistics.mean(returns),
          delta=statistics.mean(x),median=statistics.median(x),trim3=statistics.mean(sorted(x)[:-3]),
          after_06=statistics.mean(returns)-.006,capacity=sum(r["next_feasible"]==5 for r in rr),
          corp=sum(r["next_corp"]>0 for r in rr)))
proof=dict(verified_orders=verified_orders,account_days=account_days,simulations=len(d["summaries"]),
           cross_paths=len(cross["rows"]),cross_summaries=len(cross["summary"]),exploratory_next5=additional)
(O/"verification.json").write_text(json.dumps(proof,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps(proof,indent=2),flush=True)

