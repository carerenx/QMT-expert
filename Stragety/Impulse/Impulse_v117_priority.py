# 离线核验 python Stragety/Impulse/Impulse_v117_priority.py。仅输出条件观察名单，见 V117.md，无交易。
# 前20日成交额中位至少1亿，十日跌超4%优先按波动排序持12日，三日涨超2.5%按滞后动量持3日。
# 10点有量、3至90元、涨跌绝对值低于9.3%。按盘前序列查至五只，缺失的高位候选不得跳过。
from hashlib import sha256
from pathlib import Path
import json
import numpy as np
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from priority_core import rankings,resolve_prefix,feasible
from observation_core import VERSION,observe

OUT = ROOT/"v117"


def replay(label):
    m = market(label)
    codes = m.codes
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    state = dict(date=days[20],codes=codes,version=VERSION,mode="cash",targets=[],remaining=0)
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
    amount = m.amount.to_numpy()
    rows = []
    for i in range(21,len(days)):
        day = days[i]
        prior = dict(codes=codes,dates=days[i-20:i],close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amount[i-20:i])
        ranks = rankings(prior)
        stamp = day+"T10:00:00+08:00"
        px = m.bars[i,30,:,3]
        volume = m.bars[i,30,:,4]
        ref = m.reference[i]
        quote = dict(codes=codes,complete=True,time=stamp,bar_times=[stamp]*len(codes),
                     close=px,volume=volume,reference=ref)
        obs = observe(codes,days[i-20:i+1],prior,state,quote)
        state = obs["state"]
        if day<"2021-01-01":
            continue
        assert state["targets"]==[c for c in expected.loc[day] if c!="cash"]
        if obs["action"]!="evaluate" or not (obs["long_move"]<-.04 or obs["short_move"]>.025):
            continue
        mode = "dip" if obs["long_move"]<-.04 else "jump"
        order = ranks[mode]
        reasons = {}
        def valid(c):
            j = codes.index(c)
            if volume[j]<=0:
                reasons[c] = "zero"
            elif not 3<px[j]<90:
                reasons[c] = "price"
            elif abs(px[j]/ref[j]-1)>=.093:
                reasons[c] = "move"
            return c not in reasons
        chosen = resolve_prefix(order,valid)
        assert chosen["targets"]==state["targets"]
        depth = chosen["depth"]
        for k,c in enumerate(order):
            trial = resolve_prefix(order,lambda x:None if x==c else valid(x))
            assert (trial["review"]==c)==(k<depth)
            if k>=depth:
                assert trial["targets"]==state["targets"]
        checked = dict(zip(codes,ref))
        reduced = {k:feasible(v,checked) for k,v in ranks.items()}
        short = resolve_prefix(reduced[mode],valid)
        assert short["targets"]==state["targets"] and short["depth"]<=depth
        rows.append(dict(after_ref=short["depth"],after_union10=len(set(reduced["dip"][:10]+reduced["jump"][:10])),
                         pool=label,day=day,mode=mode,depth=depth,candidates=len(order),
                         picks=" ".join(chosen["targets"]),zero=list(reasons.values()).count("zero"),
                         price=list(reasons.values()).count("price"),move=list(reasons.values()).count("move"),
                         union10=len(set(ranks["dip"][:10]+ranks["jump"][:10]))))
    assert len(rows)==60
    print(label,max(x["depth"] for x in rows),flush=True)
    return rows


def watch():
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    assert sha256(raw).hexdigest()=="eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
    seed = json.loads(raw)
    prior = seed["prior"]
    assert prior["dates"][-1]=="2026-12-25" and seed["state"]["mode"]=="cash"
    assert min(np.median(prior["turnover"],axis=0)[1:])>=1e8
    names = pd.read_csv(Path(__file__).with_name("original105.csv"),dtype=str).set_index("code")
    assert list(names.index)==prior["codes"][1:]
    rows = [dict(mode=k,rank=i,code=c,name=names.at[c,"name"],label=names.at[c,"label"])
            for k,order in rankings(prior).items() for i,c in enumerate(order,1)]
    table = pd.DataFrame(rows)
    table["prior_close"] = table.code.map(dict(zip(prior["codes"],prior["close"][-1])))
    table.to_csv(OUT/"priority_20261228.csv",index=False,encoding="utf-8-sig")
    print(table[table["rank"]<=10].to_string(index=False))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    watch()
    frame = pd.DataFrame([r for label in "ABCDEF" for r in replay(label)])
    frame.to_csv(OUT/"depth.csv",index=False)
