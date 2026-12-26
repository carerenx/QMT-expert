# 离线分钟检查 python Stragety/Impulse/Impulse_v127_lots.py。无交易，见 V127.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日，10点有量、
# 3至90元、涨跌绝对值低于9.3%、20日成交额中位至少1亿。V109延迟5分钟，前两根报价。
# 3万元买入前同时预留各一手，不够或缺量则保持等分。照常先卖20分钟再买20分钟。
from math import ceil,floor
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay

OUT = ROOT/"v127"
CASH = 30000


def reserve(names,slot,bars,ref,stress):
    equal = dict.fromkeys(names,slot)
    floors = {}
    for j in names:
        if bars[j,4]<=0:
            return equal
        gross = floor(min(ref[j]*1.095,bars[j,3]*1.01)*100+1e-8)
        cost = gross*(1.00052+.001*stress)+max(5.,gross*.0003)
        floors[j] = ceil(cost*100+1e-6)/100
    if sum(floors.values())>slot*len(names) or max(floors.values())<=slot:
        return equal
    left = slot*len(names)
    budgets = {}
    for j in sorted(names,key=floors.get,reverse=True):
        budgets[j] = max(floors[j],left/(len(names)-len(budgets)))
        left -= budgets[j]
    return budgets


def independent(names,slot,bars,ref,stress):
    if np.any(bars[names,4]<=0):
        return dict.fromkeys(names,slot)
    gross = np.floor(np.minimum(1.095*ref[names],1.01*bars[names,3])*100+1e-8)
    cost = gross+gross*(.00052+.001*stress)+np.maximum(5.,gross*.0003)
    need = (np.floor(cost*100+1e-6)+1)/100
    if need.sum()>slot*len(names) or need.max()<=slot:
        return dict.fromkeys(names,slot)
    lo = 0.
    hi = slot
    for _ in range(55):
        mid = (lo+hi)/2
        if np.maximum(need,mid).sum()>slot*len(names):
            hi = mid
        else:
            lo = mid
    return dict(zip(names,np.maximum(need,lo)))


def evaluate(m,plan,year,stress,policy,folder=None):
    result,orders,daily = replay(m,plan,CASH,stress,5,5,year=year,latency=5,age=2,
                                allocate=reserve if policy=="reserve" else None)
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
        if policy=="equal":
            for name in ("orders.csv","daily.csv"):
                old = ROOT/"v126"/m.pool/f"{int(stress)}_{CASH}"/name
                pd.testing.assert_frame_equal(pd.read_csv(path/name),pd.read_csv(old),check_exact=True)
    weights = verify(m,targets,SimpleNamespace(**result),OUT,
                     allocate=independent if policy=="reserve" else None,frames=frames)
    result["max_weight"] = weights.max()
    result["over30"] = int((weights>.30).sum())
    result["weight"] = ((daily.nav-daily.cash-daily.due)/daily.nav).mean()
    return result,daily


def run(m):
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    frame = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    start = m.days.searchsorted("2021")
    assert frame.index.equals(m.days[start:]) and len(frame)==1355
    plan = np.full((len(m.days),5),-1,dtype=int)
    for i,row in enumerate(frame.values,start):
        plan[i] = [m.codes.index(c) if c!="cash" else -1 for c in row]
    ref = pd.read_csv(ROOT/"v126/fresh.csv",parse_dates=["day"])
    accounts = []
    trials = []
    for stress in (False,True):
        dates = ref[(ref.pool==m.pool)&(ref.capital==CASH)&(ref.stress==stress)]
        assert len(dates)==60 and dates.day.is_unique
        for policy in ("equal","reserve"):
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
                if policy=="equal":
                    assert filled==event.filled and abs(row["weight"]-event.weight)<1e-10
                trials.append(dict(pool=m.pool,day=event.day,mode=event.mode,stress=stress,policy=policy,
                                   filled=filled,weight=row["weight"],max_weight=row["max_weight"],attempts=row["attempts"]))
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
