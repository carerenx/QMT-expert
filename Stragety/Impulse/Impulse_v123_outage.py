# 离线分钟压力测试 python Stragety/Impulse/Impulse_v123_outage.py。无交易，见 V123.md。
# 510300十日跌超4%高波动五股12日优先，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿，10点3至90元、有量且涨跌绝对值低于9.3%。
# 每次仅一个新触发日无法核实股票名单，照常退出，比较跳过本轮、次日确认和重评。沿用V109执行。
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

OUT = ROOT/"v123"
POLICIES = ("skip","confirm","retry")


def signals(m):
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    amount = m.amount.to_numpy()
    indices = {c:j for j,c in enumerate(m.codes)}
    events = {}
    for i in range(21,len(m.days)):
        prior = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amount[i-20:i])
        ratios = prior["close"][:,0]/prior["reference"][:,0]
        px = m.bars[i,30,:,3]
        ref = m.reference[i]
        vol = m.bars[i,30,:,4]
        assert vol[0]>0
        if np.prod(ratios[-9:])*px[0]/ref[0]-1<-.04:
            duration = 12
        elif np.prod(ratios[-2:])*px[0]/ref[0]-1>.025:
            duration = 3
        else:
            continue
        order = rankings(prior)["dip" if duration==12 else "jump"]
        valid = (3<px)&(px<90)&(np.abs(px/ref-1)<.093)&(vol>0)
        picks = [indices[c] for c in order if valid[indices[c]]][:5]
        assert picks
        events[i] = (duration,picks)
    return events


def build(n,events,fault=None,policy=None):
    if fault is not None and policy not in POLICIES:
        raise ValueError("unknown policy")
    plan = np.full((n,5),-1,dtype=int)
    ready = 0
    triggers = []
    for i in sorted(events):
        if i<ready:
            continue
        triggers.append(i)
        duration,picks = events[i]
        ready = i+duration
        if i==fault:
            if policy=="retry":
                ready = i+1
                continue
            if policy=="skip":
                continue
        plan[i+int(i==fault):ready,:len(picks)] = picks
    if fault is not None and fault not in triggers:
        raise ValueError("fault outside trigger")
    return plan,triggers


def simulate(m,plan,stress):
    return replay(m,plan,100000,stress,5,5,latency=5,age=2)


def audit(m,plan,stress,key):
    result,orders,daily = simulate(m,plan,stress)
    path = OUT/m.pool/key
    path.mkdir(parents=True,exist_ok=True)
    start = m.days.searchsorted("2021")
    names = np.array(m.codes+["cash"])
    table = pd.DataFrame(names[plan[start:]],index=m.days[start:])
    targets = {d:set(r)-{-1} for d,r in zip(table.index,plan[start:])}
    table.to_csv(path/"targets.csv",index_label="day")
    orders.to_csv(path/"orders.csv",index=False)
    daily.to_csv(path/"daily.csv",index=False)
    result.update(key=key,latency=5,age=2)
    verify(m,targets,SimpleNamespace(**result),OUT)
    replay_batches(m,stress,path,2,plan_path=path/"targets.csv")
    return daily.nav.to_numpy()


def run(m):
    start = m.days.searchsorted("2021")
    events = signals(m)
    n = len(m.days)
    plan,triggers = build(n,events)
    expected = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
    assert expected.index.equals(m.days[start:]) and len(expected)==1355
    assert np.array_equal(np.array(m.codes+["cash"])[plan[start:]],expected.values)
    days = [i for i in triggers if i>=start]
    prior = pd.read_csv(ROOT/"v122"/m.pool/"events.csv",parse_dates=["day"])
    assert list(prior[(prior.policy=="base")&(prior.day>=m.days[start])].day)==list(m.days[days])
    assert len(days)==60
    for stress in (True,False):
        result,orders,daily = simulate(m,plan,stress)
        ref = ROOT/"v109"/m.pool/f"{int(stress)}_2"
        for name,frame in (("orders",orders),("daily",daily)):
            old = pd.read_csv(ref/(name+".csv"),parse_dates=[frame.columns[0]],dtype={"code":str})
            pd.testing.assert_frame_equal(frame,old,rtol=1e-12,atol=1e-8,check_dtype=False)
        base = daily.nav.to_numpy()
        for policy in POLICIES:
            rows = []
            for i in days:
                length = events[i][0]
                j = i-start
                stop = j+length
                alt,unused = build(n,events,i,policy)
                assert (alt[i]==-1).all() and np.array_equal(plan[:i],alt[:i])
                metrics,book,ledger = simulate(m,alt,stress)
                nav = ledger.nav.to_numpy()
                assert np.array_equal(base[:j],nav[:j])
                fault_orders = book[book.date==m.days[i]]
                assert (fault_orders.side==-1).all()
                relative = nav/base-1
                rows.append(dict(pool=m.pool,stress=stress,policy=policy,day=m.days[i],mode="dip" if length==12 else "jump",
                                 complete=stop<=len(base),cycle=relative[stop-1] if stop<=len(base) else np.nan,
                                 trough=relative[j:stop].min(),end=relative[-1],day1=relative[j],
                                 horizon20=relative[j+19] if j+19<len(base) else np.nan,
                                 sale=bool((fault_orders.qty<0).any()),residual=ledger.stranded.iloc[j],
                                 attempts=metrics["attempts"],changed=int((alt!=plan).any(axis=1).sum())))
            frame = pd.DataFrame(rows)
            worst = frame.loc[frame.cycle.idxmin()]
            i = m.days.get_loc(worst.day)
            alt,unused = build(n,events,i,policy)
            key = f"{int(stress)}_{policy}_{i}"
            nav = audit(m,alt,stress,key)
            assert nav[i-start+events[i][0]-1]/base[i-start+events[i][0]-1]-1==worst.cycle
            print(m.pool,stress,policy,worst.day,worst.cycle,flush=True)
            yield frame


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    frames = []
    for label in "ABCDEF":
        for frame in run(market(label)):
            frames.append(frame)
            pd.concat(frames,ignore_index=True).to_csv(OUT/"events.csv",index=False)
