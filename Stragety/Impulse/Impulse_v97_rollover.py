# 离线检查：python Stragety/Impulse/Impulse_v97_rollover.py。无交易入口，见V97.md。
# 复用V95逐日目标、V92五股组合的模拟回报。长窗跌超4%波动五股12日，短窗涨超2.5%滞后动量五股3日。
# 闭市先核对结清，次日检查现金、应收、送转、可卖仓和目标。余单等待5根，股息延迟5个交易日。
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from breadth_core import market
from main_data import ROOT
from order_journal import initialize,apply
from validation_core import check_lock

OUT = ROOT/"v97"


def exercise(db,day,a):
    key = f"{day}/{a.minute}/{a.code}"
    order = dict(key=key,code=a.code,side=int(a.side),qty=int(a.submit),limit=float(a.limit))
    assert apply(db,day,"intent",**order)["created"]
    assert not apply(db,day,"intent",**order)["created"]
    qty = abs(int(a.qty))
    if qty<a.submit:
        apply(db,day,"report",key=key,kind="cancel_requested")
    last = dict(key=key,kind="filled" if qty==a.submit else "canceled",qty=qty)
    apply(db,day,"report",**last)
    if qty:
        trade = dict(key=key,kind="trade",trade_id=key,qty=qty,price=float(a.price),fee=float(a.fee))
        apply(db,day,"report",**trade)
        apply(db,day,"report",**trade)
    result = apply(db,day,"inspect")
    assert not result["unsettled"] and abs(result["state"]["cash"]-a.cash)<1e-5


def run(db,m,signals,stress):
    folder = ROOT/"v92"/"A"/f"2021_100000_{int(stress)}_5_5"
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv")
    batches = {k:list(v.itertuples()) for k,v in orders.groupby("date")}
    calendar = daily.day.tolist()
    assert calendar==m.days[m.days.searchsorted("2021"):].strftime("%Y-%m-%d").tolist()
    first = calendar[0]
    initialize(db,day=first,cash=100000.,positions={},targets=signals[first]["targets"],
               calendar=calendar,universe=m.codes,stress=stress)
    positions = {}
    last = None
    rows = []
    cash = 100000.
    receivable = {}
    for info in daily.itertuples():
        day = info.day
        i = m.days.get_loc(day)
        actions = {}
        for c,q in positions.items():
            j = m.codes.index(c)
            net = float(m.div[i,j])
            split = float(m.split[i,j])
            if net or split!=1.:
                pay = str(m.days[i+5].date()) if net else day
                actions[c] = dict(day=day,net=net,split=split,pay=pay)
                receivable[pay] = receivable.get(pay,0.)+net*q
                positions[c] = int(q*split+1e-8)
        cash += receivable.pop(day,0.)
        account = dict(day=day,cash=cash,positions=positions,sellable=positions.copy(),open_keys=[])
        if last:
            apply(db,last,"roll",signal=signals[day],account=account,actions=actions)
        sellable = positions.copy()
        for order in batches.get(day,[]):
            exercise(db,day,order)
            c = order.code
            positions[c] = positions.get(c,0)+order.qty
            if order.qty<0:
                sellable[c] += order.qty
                if not sellable[c]:
                    del sellable[c]
            if not positions[c]:
                del positions[c]
        cash = info.cash
        result = apply(db,day,"seal",cash=cash,positions=positions,sellable=sellable,open_keys=[])
        assert result["matched"] and not result["unsettled"]
        state = result["state"]
        assert state["targets"]==signals[day]["targets"] and state["sealed"] and not state["halt"]
        due = sum(state["claims"].values())
        assert abs(due-info.due)<1e-5
        value = sum(m.close[i,m.codes.index(c)]*q for c,q in state["positions"].items())
        assert abs(value+due+state["cash"]-info.nav)<1e-5
        rows.append(dict(day=day,stress=stress,cash=cash,nav=info.nav,due=due,orders=len(state["orders"]),
                         actions=len(actions),holdings=len(positions),stranded=info.stranded))
        last = day
    audit = pd.DataFrame(rows)
    assert audit.orders.sum()==len(orders)
    print(stress,len(rows),len(orders),audit.actions.sum(),audit.due.gt(0).sum(),flush=True)
    return audit


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    m = market("A")
    observations = pd.read_csv(ROOT/"v95/replay.csv")
    signals = {r.day:json.loads(r.result)["state"] for r in observations.itertuples()}
    targets = pd.read_csv(ROOT/"v81/A/base/targets.csv",index_col=0,dtype=str)
    for day,row in zip(targets.index,targets.values):
        assert signals[day]["targets"]==[c for c in row if c!="cash"]
    reports = []
    for stress in (False,True):
        with TemporaryDirectory(dir=OUT) as temp:
            reports.append(run(Path(temp)/"audit.db",m,signals,stress))
    pd.concat(reports).to_csv(OUT/"days.csv",index=False)
