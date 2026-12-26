# 离线对账 python Stragety/Impulse/Impulse_v151_checkpoint.py。只写模拟日志，无实盘入口，见 V151.md。
# V147原池及补七池压力strict余单10分钟，完整、急跌半预算和半预算整手优先，存储并恢复预算。
# 十日跌超4%高波动五股12日优先，三日涨超2.5%滞后动量五股3日，10点有量、3至90元、
# 绝对涨跌低于9.3%、20日成交额中位至少1亿，到期再评估。回报到达后核对持仓与资金。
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
from journal_replay_core import exercise
from validation_core import check_lock

OUT = ROOT/"v151"


def replay(db,m,schedule,policy):
    name = m.pool if policy=="full" else m.pool+"_"+policy
    folder = ROOT/"v147/strict/10"/name/"1_long"
    ledger = pd.read_csv(folder/"daily.csv",index_col="day")
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    batches = {d:list(v.itertuples()) for d,v in orders.groupby("date")}
    trades = {d:list(v.itertuples()) for d,v in fills.groupby("date")}
    calendar = ledger.index.tolist()
    assert calendar==list(schedule) and len(calendar)==1355
    cash = 30000.
    initialize(db,calendar=calendar,universe=m.codes,budget_policy=policy,day=calendar[0],cash=cash,
               positions={},targets=[],stress=True)
    pos = {}
    due = {}
    rows = []
    last = None
    for info in ledger.itertuples():
        day = info.Index
        i = m.days.get_loc(day)
        plan = schedule[day]
        goals = list(plan["targets"])
        mode = plan["mode"]
        left = 0
        if goals:
            left = (11 if mode=="dip" else 2)-(i-m.days.get_loc(plan["event"]))
        actions = {}
        for c,q in pos.items():
            j = m.codes.index(c)
            net = float(m.div[i,j])
            split = float(m.split[i,j])
            if net or split!=1:
                pay = str(m.days[i+5].date()) if net else day
                actions[c] = dict(day=day,net=net,split=split,pay=pay)
                due[pay] = due.get(pay,0.)+q*net
                pos[c] = floor(q*split+1e-8)
        cash += due.pop(day,0.)
        if last:
            account = dict(day=day,cash=cash,positions=pos,sellable=pos.copy(),open_keys=[])
            signal = dict(version=VERSION,codes=m.codes,date=day,targets=goals,mode=mode,remaining=left)
            apply(db,last,"roll",signal=signal,actions=actions,account=account)
        sellable = pos.copy()
        book = batches.pop(day,[])
        legs = trades.pop(day,[])
        stats = exercise(db,m,i,pos,goals,book,legs)
        for t in legs:
            c = t.code
            pos[c] = pos.get(c,0)+int(t.qty)
            cash -= t.qty*t.price+t.fee
            assert cash>=-1e-5
            if t.qty<0:
                sellable[c] += int(t.qty)
                assert sellable[c]>=0
                if not sellable[c]:
                    del sellable[c]
            if not pos[c]:
                del pos[c]
        assert abs(cash-info.cash)<1e-5 and len(set(pos)-set(goals))==info.stranded
        assert len(set(goals)-set(pos))==info.missing and abs(sum(due.values())-info.due)<1e-5
        value = sum(n*m.close[i,m.codes.index(c)] for c,n in pos.items())
        assert abs(value+cash+info.due-info.nav)<1e-5
        result = apply(db,day,"seal",cash=cash,positions=pos,sellable=sellable,open_keys=[])
        assert result["matched"] and not result["unsettled"]
        state = result["state"]
        assert state["targets"]==goals and state["sealed"] and not state["halt"]
        assert abs(sum(state["claims"].values())-info.due)<1e-5 and state["budget_policy"]==policy
        assert len(state["orders"])==len(book) and len(state["fills"])==len(legs)
        rows.append(dict(day=day,pool=m.pool,policy=policy,orders=len(book),fills=len(legs),cash=cash,
                         actions=len(actions),due=info.due,nav=info.nav,fees=sum(t.fee for t in legs),**stats))
        last = day
    assert not trades and not batches
    return pd.DataFrame(rows)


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
                result = replay(Path(temp)/"paper.db",m,schedule,policy)
                output.append(result)
                print(k,policy,result.orders.sum(),result.fills.sum(),result.old_reject.sum(),flush=True)
            pd.concat(output,ignore_index=True).to_csv(OUT/"days.csv",index=False)
        del m
