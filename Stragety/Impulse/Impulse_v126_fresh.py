# 离线分钟检查 python Stragety/Impulse/Impulse_v126_fresh.py。无交易入口，见 V126.md。
# V81原目标，510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点3至90元、有量、涨跌绝对值低于9.3%、20日成交额中位至少1亿。
# V109延迟5分钟、前两根报价、每侧20分钟，比较连续账户与每次触发空仓起步。
from types import SimpleNamespace
from math import floor
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay

OUT = ROOT/"v126"
CAPITAL = (10000,30000,50000,100000)


def lot_cost(price,ref,stress):
    limit = floor(min(ref*1.095,price*1.01)*100+1e-8)/100
    return 100*limit*(1.00052+.001*stress)+max(5.,.03*limit)


def fresh(m,i,selected,capital,stress):
    day = m.days[i]
    view = SimpleNamespace(codes=m.codes,pool=m.pool)
    for field in ("days","bars","close","reference","sell_tax","split","div"):
        setattr(view,field,getattr(m,field)[i-1:i+1])
    plan = np.full((2,5),-1,dtype=int)
    plan[1] = selected
    result,book,ledger = replay(view,plan,capital,stress,5,5,year=str(day.date()),latency=5,age=2)
    assert len(ledger)==1 and ledger.day.iloc[0]==day and (book.side==1).all()
    start = 41 if stress else 38
    costs = {}
    gaps = []
    for j in selected:
        for t in range(start,start+20):
            prev = m.bars[i,t-2,j]
            if prev[4]>0:
                costs[m.codes[j]] = lot_cost(prev[3],m.reference[i,j],stress)
                break
        else:
            gaps.append(m.codes[j])
    expensive = [c for c,x in costs.items() if x>capital/5+1e-7]
    positions = {}
    paid = {}
    for row in book.itertuples():
        j = m.codes.index(row.code)
        assert j in selected and start<=row.minute<start+20 and row.code not in expensive+gaps
        prev = m.bars[i,row.minute-2,j]
        bar = m.bars[i,row.minute,j]
        rate = .01 if stress else .02
        assert row.submit<=prev[4]*rate and 0<=row.qty<=min(row.submit,bar[4]*rate)
        assert row.qty%100==row.submit%100==0
        assert row.limit==floor(min(m.reference[i,j]*1.095,prev[3]*1.01)*100+1e-8)/100
        if row.qty:
            assert bar[4]>0 and bar[5]>0 and row.price<=row.limit+1e-9
            px = bar[1] if stress else np.clip(bar[5]/bar[4],bar[2],bar[1])
            assert abs(row.price-px)<1e-8
            gross = row.qty*px
            fee = gross*(.00052+.001*stress)+max(5.,gross*.0003)
            assert abs(fee-row.fee)<1e-7
            paid[j] = paid.get(j,0)+gross+fee
            assert paid[j]<=capital/5+1e-6
            positions[j] = positions.get(j,0)+row.qty
    cash = capital-sum(paid.values())
    value = sum(q*m.close[i,j] for j,q in positions.items())
    assert abs(ledger.cash.iloc[0]-cash)<1e-5 and abs(result["final"]-cash-value)<1e-5
    assert ledger.missing.iloc[0]==5-len(positions)
    return dict(pool=m.pool,day=day,capital=capital,stress=stress,filled=len(positions),
                unaffordable=len(expensive),no_quote=len(gaps),other=5-len(positions)-len(expensive)-len(gaps),
                pooled_cost=sum(costs.values()) if not gaps else np.nan,
                cost_floor=5*max(costs.values()) if not gaps else np.nan,weight=value/result["final"],
                expensive=" ".join(expensive),attempts=len(book))


def run(m):
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    frame = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    start = m.days.searchsorted("2021")
    assert frame.index.equals(m.days[start:]) and len(frame)==1355
    plan = np.full((len(m.days),5),-1,dtype=int)
    targets = {}
    for i,day in enumerate(frame.index,start):
        selected = [m.codes.index(c) for c in frame.loc[day] if c!="cash"]
        plan[i,:len(selected)] = selected
        targets[day] = set(selected)
    prior = pd.read_csv(ROOT/"v122"/m.pool/"events.csv",parse_dates=["day"])
    dates = prior[(prior.policy=="base")&(prior.day>=frame.index[0])]
    assert len(dates)==60 and dates.day.is_unique
    continuous = []
    trials = []
    for stress in (False,True):
        for capital in CAPITAL:
            result,book,daily = replay(m,plan,capital,stress,5,5,latency=5,age=2)
            path = OUT/m.pool/f"{int(stress)}_{capital}"
            path.mkdir(parents=True,exist_ok=True)
            book.to_csv(path/"orders.csv",index=False)
            daily.to_csv(path/"daily.csv",index=False)
            result.update(key=path.name,latency=5,age=2)
            verify(m,targets,SimpleNamespace(**result),OUT)
            if capital==100000:
                for name in ("orders.csv","daily.csv"):
                    ref = ROOT/"v109"/m.pool/f"{int(stress)}_2"/name
                    pd.testing.assert_frame_equal(pd.read_csv(path/name),pd.read_csv(ref),check_exact=True)
            live = daily.set_index("day").loc[dates.day]
            result["full_days"] = int((live.missing==0).sum())
            continuous.append(result)
            for event in dates.itertuples():
                i = m.days.get_loc(event.day)
                assert len(targets[event.day])==5
                trial = fresh(m,i,plan[i],capital,stress)
                trial["mode"] = event.mode
                trial["continuous_filled"] = 5-live.loc[event.day,"missing"]
                trials.append(trial)
    return continuous,trials


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    accounts = []
    events = []
    for label in "ABCDEF":
        rows,tests = run(market(label))
        accounts.extend(rows)
        events.extend(tests)
        pd.DataFrame(accounts).to_csv(OUT/"accounts.csv",index=False)
        pd.DataFrame(events).to_csv(OUT/"fresh.csv",index=False)
        print(label,len(events),flush=True)
