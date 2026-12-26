# 离线演练 python Stragety/Impulse/Impulse_v120_latency.py。只读历史请求，无交易，见 V120.md。
# 改动ETF价模拟十日跌超4%高波动五股12日或三日涨超2.5%滞后动量五股3日，跌优先。
# 20日成交额中位至少1亿，10点有量，3至90元，涨跌绝对值低于9.3%。比较三线程查询顺序。
from datetime import datetime
from hashlib import sha256
import heapq
import json
import numpy as np
import pandas as pd
from check94 import bound
from observation_core import VERSION
from paired_core import parse_pair
from priority_core import rankings,request_order,resolve_prefix
from quotes94 import HERE,CODES,load,sources
from rolling_core import bounded
from verify106 import audit,MORNING,CLOSE,read
from verify110 import FOLDER

ROOT = CLOSE.parents[1]
OUT = ROOT/"v120"
LOCKS = {
    MORNING:"4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7",
    CLOSE:"9bf66271d8176ed66ac8d6bd4c1f6c5b3c097d8671212636568dbc6c41eb6856",
    FOLDER:"a49a1fb055ab65ae2181f27d1ec60c5c6cce477a63be5d7392c275f2a0beb7ed",
    ROOT/"v111/2026-12-22/close":"13e9d081e7f0755c9f1bc96b99bb9b04bc65016b307f5b390e4cae4d9700075e"
}


def first():
    day = "2026-12-21"
    days = [x[0] for x in load("510300","daily") if x[0]<day][-21:]
    arrays = [bound(c,days) for c in CODES]
    prior = dict(codes=CODES,dates=days[1:])
    for i,k in enumerate(("reference","close","turnover")):
        prior[k] = np.asarray([a[i] for a in arrays]).T.tolist()
    state = dict(date=days[-1],codes=CODES,mode="cash",targets=[],remaining=0,version=VERSION)
    data = dict(prior=prior,state=state,codes=CODES,sessions=days[1:]+[day])
    assert sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()==read(HERE/"forward98.json")["inputs"]
    prior["upper"] = prior["turnover"]
    return data


def timings(folder):
    raw = (folder/"requests.jsonl").read_bytes()
    assert sha256(raw).hexdigest()==LOCKS[folder]
    rows = [json.loads(x) for x in raw.splitlines()]
    kinds = ("minute","five") if folder in (MORNING,FOLDER) else ("daily","cross","minute")
    assert [r["name"] for r in rows]==[f"{c}_{k}.json" for c in CODES for k in kinds]
    cost = {}
    starts = []
    ends = []
    for r in rows:
        code = r["name"][:6]
        kind = r["name"][7:-5]
        assert r["url"]==sources(code)[kind]
        assert sha256((folder/r["name"]).read_bytes()).hexdigest()==r["sha256"]
        a = datetime.fromisoformat(r["start"])
        b = datetime.fromisoformat(r["end"])
        assert a<b and a.date()==b.date()
        starts.append(a)
        ends.append(b)
        cost[code,kind] = (b-a).total_seconds()
    print(folder.relative_to(ROOT),len(cost),"span",(max(ends)-min(starts)).total_seconds(),
          "peak",max(sum(a<=t<b for a,b in zip(starts,ends)) for t in starts),
          "max",max(cost.values()))
    print("slowest",max(cost,key=cost.get))
    return cost


def schedule(order,cost,wait,switch=None):
    """Replay HTTP durations only, ignoring disk, CPU and thread overhead."""
    free = [0.,0.,0.]
    done = {}
    queue = [(c,k) for c in order for k in ("minute","five")]
    if switch is not None and (wait or sorted(order)!=sorted(switch) or order[0]!=switch[0]):
        raise ValueError("invalid adaptive order")
    for i in range(len(queue)):
        if wait and i==2:
            free = [done[order[0]]]*3
        if switch is not None and i>=2 and free[0]>=done[order[0]]:
            position = {c:j for j,c in enumerate(switch)}
            queue.sort(key=lambda job:position[job[0]])
            switch = None
        c,k = queue.pop(0)
        finish = free[0]+cost[c,k]
        heapq.heapreplace(free,finish)
        done[c] = max(done.get(c,0.),finish)
    return done


def rotate(order,cost,wait,needed,switch):
    """Swap the slowest request within its own source. Preserve the duration distribution."""
    slow = max(cost,key=cost.get)
    rows = []
    for c in order:
        key = (c,slow[1])
        shifted = dict(cost)
        shifted[slow] = cost[key]
        shifted[key] = cost[slow]
        done = schedule(order,shifted,wait,switch)
        rows.append((max(done[x] for x in needed),max(done.values())))
    return np.array(rows)


def scenarios(folder,data,cost):
    day = data["sessions"][-1]
    values = np.array([parse_pair(c,day,read(folder/f"{c}_minute.json"),read(folder/f"{c}_five.json")) for c in CODES]).T
    prior = data["prior"]
    assert np.array_equal(values[0],prior["close"][-1])
    ranks = rankings(prior)
    stamp = day+"T10:00:00+08:00"
    quote = dict(codes=CODES,complete=True,time=stamp,bar_times=[stamp]*len(CODES),
                 reference=values[0],volume=values[1])
    saved = read(folder/"result.json")
    assert data["state"]["mode"]=="cash"
    for i,k in enumerate(("minute","five"),2):
        actual = bounded(**data,quote=dict(quote,close=values[i]))
        assert actual[0]==(saved[k] if folder==MORNING else saved["diagnostics"][k]["low"])
        assert all(r["state"]["mode"]=="cash" for r in actual)
    for mode,factor in (("dip",.94),("jump",1.06)):
        needed = {"510300"}
        targets = []
        for i in (2,3):
            prices = values[i].copy()
            prices[0] = round(factor*values[0,0],3)
            low,high = bounded(**data,quote=dict(quote,close=prices))
            for result in (low,high):
                assert result["state"]["mode"]==mode
                targets.append(result["state"]["targets"])
            def valid(c):
                j = CODES.index(c)
                return bool(3<prices[j]<90 and abs(prices[j]/values[0,j]-1)<.093 and values[1,j]>0)
            selection = resolve_prefix(ranks[mode],valid)
            assert selection["targets"]==targets[-1]
            needed.update(ranks[mode][:selection["depth"]])
        assert all(t==targets[0] for t in targets)
        for policy in ("original","interleave","directed","adaptive"):
            direction = mode if policy=="directed" else None
            order = CODES if policy=="original" else request_order(CODES,set(),[],ranks,direction)
            switch = request_order(CODES,set(),[],ranks,mode) if policy=="adaptive" else None
            done = schedule(order,cost,policy=="directed",switch)
            shifted = rotate(order,cost,policy=="directed",needed,switch)
            yield dict(day=day,mode=mode,policy=policy,targets=" ".join(targets[0]),stocks=len(needed)-1,
                       etf=done["510300"],slow_etf=shifted[0,1],worst_full=shifted[:,1].max(),
                       worst_critical=shifted[:,0].max(),median_full=np.median(shifted[:,1]),critical=max(done[c] for c in needed),full=max(done.values()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    second = audit()
    costs = {f:timings(f) for f in LOCKS}
    table = pd.DataFrame([r for f,d in ((MORNING,first()),(FOLDER,second)) for r in scenarios(f,d,costs[f])])
    print(table.to_string(index=False))
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT/"timings.csv",index=False)
