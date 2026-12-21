# 离线核验 python Stragety/Impulse/Impulse_v105_resolve.py。无交易入口，见 V105.md。
# V81十日跌超4%优先选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 10点3至90元、有量、涨跌绝对值低于9.3%。20日成交额中位≥1亿，目标分歧时逐股核实历史额。
import numpy as np
import pandas as pd
import main_core
from breadth_core import POOLS
from validation_data import listed
from main_data import ROOT
from observation_core import VERSION,observe
from liquidity_core import resolve
from validation_core import check_lock

OUT = ROOT/"v105"


def run(label):
    main_core.DATA = POOLS[label]
    main_core.STOCKS = listed(main_core.DATA)
    m = main_core.Market()
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    codes = m.codes
    exact = m.amount.to_numpy()
    volume = m.bars[:,:,:,4].sum(axis=1)
    floor = (m.bars[:,:,:,2].min(axis=1)-.011)*np.maximum(volume-100,0)
    cap = (m.bars[:,:,:,1].max(axis=1)+.011)*(volume+100)
    assert (floor[:,1:]<=exact[:,1:]).all() and (cap[:,1:]>=exact[:,1:]).all()
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
    state = dict(date=days[20],version=VERSION,mode="cash",remaining=0,targets=[],codes=codes)
    oracle = state
    naive = state
    rows = []
    log = []
    for i in range(21,len(days)):
        day = days[i]
        sessions = days[i-20:i+1]
        stamp = day+"T10:00:00+08:00"
        quote = dict(codes=codes,time=stamp,bar_times=[stamp]*len(codes),complete=True,
                     reference=m.reference[i],close=m.bars[i,30,:,3],volume=m.bars[i,30,:,4])
        prior = dict(codes=codes,dates=sessions[:-1],close=m.close[i-20:i],reference=m.reference[i-20:i],
                     turnover=floor[i-20:i],upper=cap[i-20:i])
        def lookup(code,date):
            k = days.index(date)
            assert i-20<=k<i and code in codes[1:]
            return dict(code=code,day=date,amount=float(exact[k,codes.index(code)]))
        state,trace = resolve(codes,sessions,prior,state,quote,lookup)
        naive = observe(codes,sessions,prior,naive,quote)["state"]
        oracle = observe(codes,sessions,dict(prior,turnover=exact[i-20:i]),oracle,quote)["state"]
        assert state==oracle
        log.extend(dict(pool=label,decision=day,**r) for r in trace)
        if day>="2021-01-01":
            assert state["targets"]==[c for c in expected.loc[day] if c!="cash"]
            rows.append(dict(pool=label,day=day,mode=state["mode"],left=state["remaining"],
                             targets=" ".join(state["targets"]),lookups=len(trace),
                             lower_diff=naive["targets"]!=state["targets"],state_diff=naive!=state))
    assert len(rows)==1355
    print(label,len(log),sum(r["lower_diff"] for r in rows),flush=True)
    return rows,log


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    log = []
    for label in "ABCDEF":
        part,events = run(label)
        rows.extend(part)
        log.extend(events)
    frame = pd.DataFrame(rows)
    ref = pd.read_csv(ROOT/"v103/detail.csv")
    assert frame[["pool","day"]].equals(ref[["pool","day"]])
    assert np.array_equal(frame.lookups.gt(0),ref.wide_stop)
    frame.to_csv(OUT/"days.csv",index=False)
    pd.DataFrame(log).to_csv(OUT/"lookups.csv",index=False)
    print(frame[frame.lookups.gt(0)].to_string(index=False))
