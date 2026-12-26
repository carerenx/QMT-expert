# 离线分钟回放 python Stragety/Impulse/Impulse_v139_diversification.py。无实盘入口，见 V139.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。
# 只在急跌分支限制新买到半仓，对照五股前20日分散程度N<2才限制。V137成交和到期退出。
import numpy as np
import pandas as pd
from main_data import ROOT
from breadth_core import market
from validation_core import check_lock
from event_core import schedule
from risk_replay_core import paths,compare

OUT = ROOT/"v139"


def breadth(returns):
    if returns.shape!=(20,5) or not np.isfinite(returns).all():
        raise ValueError("invalid returns")
    risk = np.std(returns,ddof=1,axis=0).sum()
    variance = np.var(returns.sum(axis=1),ddof=1)
    if risk<=0:
        raise ValueError("constant basket")
    if variance==0:
        return float("inf")
    score = risk*risk/variance
    cov = np.cov(returns.T)
    assert np.isclose(cov.sum(),variance)
    assert np.isclose(np.sqrt(np.diag(cov)).sum(),risk)
    return float(score)


def decisions(m,labels):
    scores = {}
    limits = {"conditional":{},"half":{}}
    for d,label in labels.items():
        date = pd.Timestamp(d)
        for by_day in limits.values():
            by_day[date] = 1.
        if label["mode"]!="dip":
            continue
        event = label["event"]
        if event not in scores:
            i = m.days.get_loc(event)
            assert i>=20 and event<=d and m.days[i-20]>=pd.Timestamp("2020-01-01")
            indices = [m.codes.index(c) for c in label["targets"]]
            ratios = m.close[i-20:i,indices]/m.reference[i-20:i,indices]
            scores[event] = breadth(np.log(ratios))
        if scores[event]<2:
            limits["conditional"][date] = .5
        limits["half"][date] = .5
    return limits,scores


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    base = paths()
    results = []
    events = []
    for label in "ADBCEF":
        m = market(label)
        labels = schedule(m)
        limits,scores = decisions(m,labels)
        assert len(scores)==23
        events.extend(dict(pool=label,event=d,score=s,limited=s<2) for d,s in scores.items())
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
        for arm,by_day in limits.items():
            first = min((str(d.date()) for d,r in by_day.items() if r<1),default="9999")
            for x in base[base.pool==label].itertuples():
                results.append(compare(m,plans,x,OUT,arm,first,by_day))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
        pd.DataFrame(events).to_csv(OUT/"events.csv",index=False)
