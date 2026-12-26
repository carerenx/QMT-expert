# 离线复核 python Stragety/Impulse/Impulse_v152_restart.py。只写模拟账本，无实盘入口，见 V152.md。
# V81十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%则取滞后动量五股持3日。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。到期再评估。
# V147三种预算，压力下先卖后买，纯退出最长60分钟，逐分钟恢复，余量再撮合10分钟。
from collections import defaultdict
from math import floor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool
from fixed_pool_core import decisions
from check_pool142 import labels
from observation_core import VERSION
from order_journal import initialize,apply
from journal_replay_core import quote
from rematch_core import Router
from validation_core import check_lock

OUT = ROOT/"v152"


def session(db,m,i,state,indices):
    day = state["day"]
    router = Router(10,early=True)
    router.begin(m,i,True,indices)
    cash = state["cash"]
    events = defaultdict(list)
    names = sorted(set(state["opening"])|set(state["targets"]))
    counts = dict(minutes=0,batches=0,repeats=0,callbacks=0)
    while not state["finished"]:
        t = state["minute"]+1
        reports = [dict(day=day,args=args) for args in events.pop(t,[])]
        data = dict(minute=t,reports=reports,quotes={c:quote(m,i,t,c) for c in names})
        result = apply(db,day,"minute",**data)
        state = result["state"]
        assert state["minute"]==t and not state["halt"]
        counts["minutes"] += 1
        counts["callbacks"] += len(reports)
        if result["created"] or reports:
            again = apply(db,day,"minute",**data)
            assert not again["created"] and not again["requests"] and again["state"]==state
            counts["repeats"] += 1
        # No t-bar is visible to the order generator. Only the simulator sees it now.
        router.advance(t,events)
        counts["batches"] += int(result["created"])
        for request in result["requests"]:
            router.place(t,request,"strict",events)
    orders,balance = router.close(cash)
    assert not events and abs(balance-state["cash"])<1e-5
    assert len(orders)==len(state["orders"]) and len(router.trades)==len(state["fills"])
    counts.update(pinned=int("budget_stamp" in state),extended=int(state["extended"]))
    return state,orders,router.trades,counts


def generate(db,m,schedule,policy):
    calendar = list(schedule)
    assert len(calendar)==1355 and calendar[0]=="2021-01-04" and calendar[-1]=="2026-08-06"
    indices = {c:j for j,c in enumerate(m.codes)}
    cash = 30000.
    initialize(db,calendar=calendar,universe=m.codes,budget_policy=policy,stepped=True,
               day=calendar[0],cash=cash,positions={},targets=[],stress=True)
    pos = {}
    due = defaultdict(float)
    rows = []
    metrics = []
    batches = []
    trades = []
    last = None
    for day,plan in schedule.items():
        i = m.days.get_loc(day)
        goals = list(plan["targets"])
        mode = plan["mode"]
        left = 0
        if goals:
            left = (11 if mode=="dip" else 2)-(i-m.days.get_loc(plan["event"]))
        actions = {}
        for c,n in pos.items():
            j = indices[c]
            net = float(m.div[i,j])
            split = float(m.split[i,j])
            if net or split!=1:
                pay = str(m.days[i+5].date()) if net else day
                actions[c] = dict(day=day,net=net,split=split,pay=pay)
                due[pay] += n*net
                pos[c] = floor(n*split+1e-8)
        cash += due.pop(day,0.)
        if last:
            account = dict(day=day,cash=cash,positions=pos,sellable=pos.copy(),open_keys=[])
            signal = dict(version=VERSION,codes=m.codes,date=day,targets=goals,mode=mode,remaining=left)
            opening = apply(db,last,"roll",signal=signal,actions=actions,account=account)
        else:
            opening = apply(db,day,"inspect")
        assert opening["state"]["targets"]==goals and opening["state"]["budget_policy"]==policy
        sellable = pos.copy()
        state,book,legs,counts = session(db,m,i,opening["state"],indices)
        batches.extend(book)
        trades.extend(legs)
        for stamp,c,start,t,qty,price,fee,detail in legs:
            assert stamp==m.days[i] and start<=t<=start+10 and detail==t+2
            pos[c] = pos.get(c,0)+qty
            cash -= qty*price+fee
            assert cash>=-1e-5 and pos[c]>=0
            if qty<0:
                sellable[c] += qty
                assert sellable[c]>=0
                if not sellable[c]:
                    del sellable[c]
            if not pos[c]:
                del pos[c]
        sealed = apply(db,day,"seal",cash=cash,positions=pos,sellable=sellable,open_keys=[])
        assert sealed["matched"] and not sealed["unsettled"] and sealed["state"]["sealed"]
        assert abs(sum(state["claims"].values())-sum(due.values()))<1e-5
        missing = len(set(goals)-set(pos))
        stranded = len(set(pos)-set(goals))
        value = sum(n*m.close[i,indices[c]] for c,n in pos.items())
        rows.append(dict(day=day,cash=cash,due=sum(due.values()),nav=value+cash+sum(due.values()),
                         targets=len(goals),missing=missing,stranded=stranded,blocked=bool(missing and stranded),
                         waiting=state["waiting"],skipped=state["skipped"]))
        metrics.append(dict(day=day,pool=m.pool,policy=policy,orders=len(book),fills=len(legs),
                            fees=sum(v[6] for v in legs),**counts))
        last = day
    tables = dict(orders=pd.DataFrame(batches,columns="date minute code side submit limit qty price fee cash".split()),
                  fills=pd.DataFrame(trades,columns="date code start minute qty price fee detail".split()),
                  daily=pd.DataFrame(rows))
    return tables,pd.DataFrame(metrics)


def compare(tables,pool,policy):
    name = pool if policy=="full" else pool+"_"+policy
    dest = OUT/name
    dest.mkdir(exist_ok=True)
    for key,df in tables.items():
        if "date" in df:
            df["date"] = df.date.dt.strftime("%Y-%m-%d")
        df.to_csv(dest/(key+".csv"),index=False)
    source = ROOT/"v147/strict/10"/name/"1_long"
    for key,df in tables.items():
        old = pd.read_csv(source/(key+".csv"),dtype={"code":str})
        pd.testing.assert_frame_equal(df,old,check_dtype=False,rtol=0,atol=1e-7,obj=name+"/"+key)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    cache,days = market_cache(set(pools.original)|set(pools.turn7),OUT)
    print("coverage",len(cache),days[0],days[-1],flush=True)
    output = []
    for k in ("turn7","original"):
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        targets,signals = decisions(m)
        targets.index = targets.index.strftime("%Y-%m-%d")
        schedule = labels(targets,signals)
        for policy in ("full","half","lots"):
            with TemporaryDirectory(dir=OUT) as temp:
                tables,result = generate(Path(temp)/"paper.db",m,schedule,policy)
                compare(tables,k,policy)
                output.append(result)
                print(k,policy,result.orders.sum(),result.fills.sum(),result.minutes.sum(),flush=True)
            pd.concat(output,ignore_index=True).to_csv(OUT/"days.csv",index=False)
        del m
