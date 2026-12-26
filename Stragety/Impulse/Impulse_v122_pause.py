# 离线分钟诊断 python Stragety/Impulse/Impulse_v122_pause.py。无实盘入口，见 V122.md。
# 510300十日跌超4%取高波动五股12日优先，三日涨超2.5%取滞后动量五股3日。
# 20日成交额中位至少1亿，10点3至90元且涨跌绝对值低于9.3%、有量。
# 新选股遇零量时比较全池暂停、关键股暂停或隔夜核实。到期卖出照常，沿用V109执行。
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from priority_core import rankings
from validation_core import check_lock
from wallet_core import replay
from verify92 import verify
from batch_check import replay_batches

OUT = ROOT/"v122"
POLICIES = ("base","all","key","overnight")


def select(order,eligible,zero):
    picks = []
    review = []
    for j in order:
        if not eligible[j]:
            continue
        if zero[j]:
            review.append(j)
            continue
        picks.append(j)
        if len(picks)==5:
            break
    return picks,review


def schedules(m):
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    n = len(m.days)
    plans = {k:np.full((n,5),-1,dtype=int) for k in POLICIES}
    left = dict.fromkeys(POLICIES,0)
    indices = {c:j for j,c in enumerate(m.codes)}
    amount = m.amount.to_numpy()
    events = []
    pending = None
    for i in range(21,n):
        prior = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amount[i-20:i])
        ratios = prior["close"][:,0]/prior["reference"][:,0]
        px = m.bars[i,30,:,3]
        ref = m.reference[i]
        etf = px[0]/ref[0]
        zero = m.bars[i,30,:,4]==0
        assert not zero[0]
        mode = None
        if np.prod(ratios[-9:])*etf-1<-.04:
            mode = "dip"
        elif np.prod(ratios[-2:])*etf-1>.025:
            mode = "jump"
        if mode:
            order = [indices[c] for c in rankings(prior)[mode]]
            eligible = (3<px)&(px<90)&(np.abs(px/ref-1)<.093)
            picks,review = select(order,eligible,zero)
            assert picks
        for k in POLICIES:
            if left[k]:
                if k=="overnight" and pending is not None:
                    plans[k][i,:len(pending)] = pending
                    pending = None
                else:
                    plans[k][i] = plans[k][i-1]
                left[k] -= 1
            elif mode:
                pause = bool(zero.any()) if k=="all" else bool(review) and k!="base"
                events.append(dict(pool=m.pool,policy=k,day=m.days[i],mode=mode,paused=pause,
                                   sensitive=" ".join(m.codes[j] for j in review),any_zero=bool(zero.any())))
                if not pause:
                    plans[k][i,:len(picks)] = picks
                elif k=="overnight":
                    pending = picks.copy()
                else:
                    continue
                left[k] = 11 if mode=="dip" else 2
    return plans,pd.DataFrame(events)


def run(m):
    start = m.days.searchsorted("2021")
    expected = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
    assert len(expected)==1355 and expected.index.equals(m.days[start:])
    plans,events = schedules(m)
    names = np.array(m.codes+["cash"])
    assert np.array_equal(names[plans["base"][start:]],expected.values)
    folder = OUT/m.pool
    folder.mkdir(parents=True,exist_ok=True)
    events.to_csv(folder/"events.csv",index=False)
    events = events[events.day>=expected.index[0]]
    hist = pd.read_csv(ROOT/"v121/exposure.csv",parse_dates=["day"])
    hist = hist[(hist.pool==m.pool)&hist.trigger]
    base = events[events.policy=="base"]
    assert list(hist.day)==list(base.day)
    assert list(hist.candidate_zero)==list(base.sensitive!="")
    assert list(hist.any_zero)==list(base.any_zero)
    baseline = {}
    for policy,plan in plans.items():
        table = pd.DataFrame(names[plan[start:]],index=expected.index)
        targets = {d:set(r)-{-1} for d,r in zip(expected.index,plan[start:])}
        changed = (plan[start:]!=plans["base"][start:]).any(axis=1)
        paused = events[(events.policy==policy)&events.paused]
        for stress in (False,True):
            result,orders,daily = replay(m,plan,100000,stress,5,5,latency=5,age=2)
            key = f"{int(stress)}_{policy}"
            path = folder/key
            path.mkdir(exist_ok=True)
            orders.to_csv(path/"orders.csv",index=False)
            daily.to_csv(path/"daily.csv",index=False)
            table.to_csv(path/"targets.csv")
            sales = orders[orders.date.isin(paused.day)]
            assert (sales.side<0).all() and (daily[daily.day.isin(paused.day)].targets==0).all()
            result.update(key=key,policy=policy,latency=5,age=2,changed=int(changed.sum()),
                          pauses=len(paused),dip=int((paused["mode"]=="dip").sum()),
                          sale_days=sales.date.nunique(),sold_days=sales[sales.qty<0].date.nunique(),
                          residual_days=int((daily[daily.day.isin(paused.day)].stranded>0).sum()))
            verify(m,targets,SimpleNamespace(**result),OUT)
            replay_batches(m,stress,path,2,plan_path=path/"targets.csv")
            if policy=="base":
                ref = ROOT/"v109"/m.pool/f"{int(stress)}_2"
                for file in ("orders.csv","daily.csv"):
                    pd.testing.assert_frame_equal(pd.read_csv(path/file),pd.read_csv(ref/file),check_exact=True)
                baseline[stress] = daily.nav
            relative = daily.nav/baseline[stress]
            result["end_relative"] = relative.iloc[-1]-1
            result["min_relative"] = relative.min()-1
            result["weight"] = ((daily.nav-daily.cash-daily.due)/daily.nav).mean()
            yield result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    for label in "DAFBCE":
        rows.extend(run(market(label)))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
