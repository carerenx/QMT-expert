# 离线分钟检查 python Stragety/Impulse/Impulse_v128_limits.py。无交易，见 V128.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日，10点有量、
# 3至90元、涨跌绝对值低于9.3%、20日成交额中位至少1亿。V109延迟5分钟，前两根报价。
# 3万元一手预留对照，测试2%重报价差和25%单股新买预算上限。先卖后买各20分钟。
from functools import partial
from lot_core import reserve,independent
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay

OUT = ROOT/"v128"
CASH = 30000


def evaluate(m,plan,year,stress,policy,folder=None):
    cap = .25 if policy in ("cap","both") else None
    buffer = .02 if policy in ("buffer","both") else 0.
    result,orders,daily = replay(m,plan,CASH,stress,5,5,year=year,latency=5,age=2,
                                allocate=partial(reserve,buffer=buffer),entry_cap=cap)
    result.update(policy=policy,age=2,latency=5,key=f"{int(stress)}_{policy}")
    start = m.days.searchsorted(str(year))
    targets = {d:set(r)-{-1} for d,r in zip(m.days[start:],plan[start:],strict=True)}
    frames = (orders,daily)
    if folder is not None:
        path = folder/result["key"]
        path.mkdir(parents=True,exist_ok=True)
        orders.to_csv(path/"orders.csv",index=False)
        daily.to_csv(path/"daily.csv",index=False)
        frames = None
        if policy=="reserve":
            for name in ("orders.csv","daily.csv"):
                old = ROOT/"v127"/m.pool/result["key"]/name
                pd.testing.assert_frame_equal(pd.read_csv(path/name),pd.read_csv(old),check_exact=True)
    weights = verify(m,targets,SimpleNamespace(**result),OUT,
                     allocate=partial(independent,buffer=buffer),frames=frames,entry_cap=cap)
    result["max_weight"] = weights.max()
    result["over30"] = int((weights>.30).sum())
    result["weight"] = ((daily.nav-daily.cash-daily.due)/daily.nav).mean()
    retried = 0
    recovered = 0
    for code,g in orders[orders.side==1].groupby(["date","code"]):
        if g.qty.iloc[0]==0:
            retried += int(len(g)>1)
            recovered += int(g.qty.sum()>0)
    result.update(retried=retried,recovered=recovered)
    return result,daily


def run(m):
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    frame = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    start = m.days.searchsorted("2021")
    assert frame.index.equals(m.days[start:]) and len(frame)==1355
    plan = np.full((len(m.days),5),-1,dtype=int)
    for i,row in enumerate(frame.values,start):
        plan[i] = [m.codes.index(c) if c!="cash" else -1 for c in row]
    ref = pd.read_csv(ROOT/"v127/fresh.csv",parse_dates=["day"])
    accounts = []
    trials = []
    for stress in (False,True):
        dates = ref[(ref.pool==m.pool)&(ref.policy=="reserve")&(ref.stress==stress)]
        assert len(dates)==60 and dates.day.is_unique
        for policy in ("reserve","cap","buffer","both"):
            result,ledger = evaluate(m,plan,2021,stress,policy,OUT/m.pool)
            result["full"] = int(ledger.set_index("day").loc[dates.day,"missing"].eq(0).sum())
            accounts.append(result)
            for event in dates.itertuples():
                i = m.days.get_loc(event.day)
                view = SimpleNamespace(codes=m.codes,pool=m.pool)
                for field in ("days","bars","close","reference","sell_tax","split","div"):
                    setattr(view,field,getattr(m,field)[i-1:i+1])
                row,daily = evaluate(view,plan[i-1:i+1],str(event.day.date()),stress,policy)
                filled = 5-int(daily.missing.iloc[0])
                assert len(daily)==1 and daily.targets.iloc[0]==5
                if policy=="reserve":
                    assert filled==event.filled and abs(row["weight"]-event.weight)<1e-10
                trials.append(dict(pool=m.pool,day=event.day,mode=event.mode,stress=stress,policy=policy,
                                   filled=filled,retried=row["retried"],recovered=row["recovered"],weight=row["weight"],max_weight=row["max_weight"],attempts=row["attempts"]))
    return accounts,trials


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    accounts = []
    trials = []
    for label in "ABCDEF":
        rows,events = run(market(label))
        accounts.extend(rows)
        trials.extend(events)
        pd.DataFrame(accounts).to_csv(OUT/"accounts.csv",index=False)
        pd.DataFrame(trials).to_csv(OUT/"fresh.csv",index=False)
        print(label,len(trials),flush=True)
