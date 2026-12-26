# 离线演练 python Stragety/Impulse/Impulse_v120_latency.py。只读历史请求，无交易，见 V120.md。
# 改动ETF价模拟十日跌超4%高波动五股12日或三日涨超2.5%滞后动量五股3日，跌优先。
# 20日成交额中位至少1亿，10点有量，3至90元，涨跌绝对值低于9.3%。比较三线程查询顺序。
import heapq
import numpy as np
import pandas as pd
from archive_core import ROOT,LOCKS,first,timings
from paired_core import parse_pair
from priority_core import rankings,request_order,resolve_prefix
from quotes94 import CODES
from rolling_core import bounded
from verify106 import audit,MORNING,read
from verify110 import FOLDER

OUT = ROOT/"v120"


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
