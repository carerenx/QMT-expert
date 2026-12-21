# 离线检查 python Stragety/Impulse/Impulse_v103_bounds.py。无交易入口，见 V103.md。
# 滚动20日成交额上下界，中位≥1亿。10点股价3至90元、涨跌绝对值低于9.3%、有量。
# 510300十日跌超4%优先选五只高波动股12日，三日涨超2.5%选滞后动量五股3日。两端分歧需复核。
import numpy as np
import pandas as pd
import main_core
from breadth_core import POOLS
from validation_data import listed
from main_data import ROOT
from observation_core import VERSION,observe
from rolling_core import advance,bounded
from validation_core import check_lock

OUT = ROOT/"v103"


def run(label):
    main_core.DATA = POOLS[label]
    main_core.STOCKS = listed(main_core.DATA)
    m = main_core.Market()
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    codes = m.codes
    exact = m.amount.to_numpy()
    volume = m.bars[:,:,:,4].sum(axis=1)
    lower = m.bars[:,:,:,2].min(axis=1)*volume
    upper = m.bars[:,:,:,1].max(axis=1)*volume
    bad = (lower>exact+.01)|(upper<exact-.01)
    wide_low = (m.bars[:,:,:,2].min(axis=1)-.011)*np.maximum(volume-100,0)
    wide_high = (m.bars[:,:,:,1].max(axis=1)+.011)*(volume+100)
    exceptions = []
    for i,j in zip(*np.where(bad)):
        if not j:
            continue
        exceptions.append(dict(pool=label,day=days[i],code=codes[j],shares=volume[i,j],
                               exact=exact[i,j],lower=lower[i,j],upper=upper[i,j],
                               error=max(lower[i,j]-exact[i,j],exact[i,j]-upper[i,j]),
                               widened=not (wide_low[i,j]<=exact[i,j]<=wide_high[i,j])))
    pd.DataFrame(exceptions).to_csv(OUT/f"{label}_exceptions.csv",index=False)
    print(label,len(exceptions),sum(r["widened"] for r in exceptions),flush=True)
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
    state = dict(date=days[20],version=VERSION,mode="cash",remaining=0,targets=[],codes=codes)
    values = dict(close=m.close,reference=m.reference,turnover=lower,upper=upper)
    prior = dict(codes=codes,dates=days[1:21],**{k:v[1:21] for k,v in values.items()})
    rows = []
    for i in range(21,len(days)):
        day = days[i]
        calendar = days[i-20:i+1]
        stamp = day+"T10:00:00+08:00"
        quote = dict(codes=codes,time=stamp,bar_times=[stamp]*len(codes),complete=True,
                     reference=m.reference[i],close=m.bars[i,30,:,3],volume=m.bars[i,30,:,4])
        for k,v in values.items():
            assert np.array_equal(prior[k],v[i-20:i])
        low,high = bounded(codes,calendar,prior,state,quote)
        widened = dict(prior,turnover=wide_low[i-20:i],upper=wide_high[i-20:i])
        left,right = bounded(codes,calendar,widened,state,quote)
        truth = observe(codes,calendar,dict(prior,turnover=exact[i-20:i]),state,quote)
        state = truth["state"]
        if day>="2021-01-01":
            assert state["targets"]==[c for c in expected.loc[day] if c!="cash"]
            unsure = low["state"]!=high["state"]
            wrong = low["state"]!=state
            rows.append(dict(pool=label,day=day,mode=state["mode"],action=truth["action"],
                             strict_stop=bool((np.median(prior["turnover"],axis=0)[1:]<1e8).any()),
                             uncertain_count=high["eligible"]-low["eligible"],unsure=unsure,
                             wide_stop=left["state"]!=right["state"],
                             wide_missed=left["state"]==right["state"]!=state,
                             low_wrong=wrong,missed=wrong and not unsure,
                             outside=int(bad[i-20:i,1:].sum())))
        bar = dict(day=day,codes=codes,**{k:v[i] for k,v in values.items()})
        prior = advance(prior,day,calendar,bar)
    assert len(rows)==1355
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    frame = pd.concat([run(c) for c in "ABCDEF"],ignore_index=True)
    frame.to_csv(OUT/"detail.csv",index=False)
    frame["uncertain"] = frame.uncertain_count.gt(0)
    summary = frame.groupby("pool")[["strict_stop","uncertain","unsure","low_wrong","missed","wide_stop","wide_missed"]].sum()
    summary.to_csv(OUT/"summary.csv")
    print(summary)
