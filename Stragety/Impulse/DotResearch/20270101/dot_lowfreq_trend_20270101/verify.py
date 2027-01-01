from pathlib import Path
import csv,json,statistics,collections
import pandas as pd
import numpy as np
p=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_lowfreq_trend_20270101")
def rd(q):
    with (p/q).open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
def load(q):return json.loads((p/q).read_text(encoding="utf-8"))
r=load("result.json");ad=load("adaptive_result.json");ex=load("exposure_result.json")
dates=pd.read_csv(p.parent/"v64/data/calendar.csv").date.astype(str).tolist();idx={d:i for i,d in enumerate(dates)}
with (p.parent/"dot_regime_20270101/states.csv").open(encoding="utf-8") as f:state={x["day"]:x["eligible"]=="True" for x in csv.DictReader(f)}
counts={}
for name,obj,keys,comp in [("rounds.csv",r,("pool","scope","period","variant","H"),"diagnostic_compound"),("adaptive_rounds.csv",ad,("pool","scope","period","variant"),"compound")]:
    rows=rd(name);counts[name]=len(rows);g=collections.defaultdict(list)
    for x in rows:
        assert int(x["length"])==idx[x["end"]]-idx[x["start"]]
        assert 3<=int(x["n"])<=5 and len(x["names"].split())==int(x["n"])
        assert abs(float(x["net06"])-float(x["gross"])+.006*int(x["n"])/5)<1e-12
        if x["scope"]=="cash":assert all(state[dates[i]] for i in range(idx[x["start"]],idx[x["end"]]))
        if name=="adaptive_rounds.csv":
            if x["exit_reason"]=="trailing10":assert float(x["trigger_dd"])<=-.10
            if x["exit_reason"]=="majority_trend":assert int(x["length"])>=10
        g[tuple(x[k] for k in keys)].append(x)
    for x in obj["summary"]:
        rr=sorted(g[tuple(str(x[k]) for k in keys)],key=lambda y:y["start"])
        assert len(rr)==x["n"]
        eq=1.
        for i,y in enumerate(rr):
            if i:assert rr[i-1]["end"]<y["start"]
            eq*=1+float(y["net06"])
            assert abs(eq-float(y["compound"]))<1e-10
        assert abs(eq-1-x[comp])<1e-10
        if len(rr)>3:
            dif=[float(z["gross"])-float(z["pool_return"]) for z in rr]
            assert abs(statistics.mean(sorted(dif)[:-3])-x["trim3"])<1e-12
assert counts["rounds.csv"]==r["paths"] and counts["adaptive_rounds.csv"]==ad["rows"]
draws=rd("exposure_random.csv");assert len(draws)==ex["draws"];g=collections.defaultdict(list)
for v in draws:g[v["pool"],v["period"]].append(v)
for s in ex["summary"]:
    z=g[s["pool"],s["period"]];x=np.array([float(w["compound"]) for w in z])
    assert len(z)==500 and int((s["gate"]>x).sum())==s["gate_beats"]
    assert abs(np.percentile(x,5)-s["random_p5"])<1e-12 and abs(np.median(x)-s["random_median"])<1e-12
proof=dict(rounds=counts,random_draws=len(draws),fixed_matches=ad["baseline_match"],reconstructed=ex["reconstructed"])
(p/"verification.json").write_text(json.dumps(proof,indent=2),encoding="utf-8")
print(json.dumps(proof))
