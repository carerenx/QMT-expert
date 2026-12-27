# 离线归因 python Stragety/Impulse/Impulse_v217_boundary.py。无实盘接口，见V217.md。
# 复核6月9日急跌半预算、高波动五股12日、25%单股限额。未确认不追加，比较2%一手预留线上下各一分。
# 逐日查补七为何现金较多仍缺600176。沿用2分钟前报价、1%容量、实际上市日和两种一价撮合。
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd
from balance_swap_core import FIRST,EXIT,opening,read,swap
from buffered_core import allocate_budget
from capital_window_core import POOLS,RULES
from lot_affordability_core import lot
from main_data import ROOT
from omission_core import load
from order_journal import digest
from paired_replay_core import simulate

OUT = ROOT/"v217"
EXTRA = "002185"
MISSING = "600176"


def sides(threshold):
    center = Decimal(str(threshold))
    assert center>1 and center==center.quantize(Decimal(".01"))
    return [float(center+step) for step in (Decimal("-.01"),Decimal(".01"))]


def remove_lot(state,quotes,codes,change):
    pos = state["positions"].copy()
    assert pos[EXTRA]==200 and change>0 and MISSING not in pos
    pos[EXTRA] -= 100
    base = dict(state,positions=pos,cash=state["cash"]+change,orders={},budget=None)
    simulated = allocate_budget(base,41,codes,quotes,exposure=.5,entry_cap=.25)
    return simulated["budget"][MISSING]


def decompose(state,quotes):
    assert not state["halt"] and state["mode"]=="dip" and set(quotes)==set(state["targets"])
    assert state["remaining"]>=9 or not state["recovery"]["confirmed"]
    pos = state["positions"]
    cash = state["cash"]
    held = sum(n*quotes[c]["close"] for c,n in pos.items())
    budget = max(0.,(cash-held)/2)
    slots = state["initial_budget"]
    assert set(slots)==set(quotes)-set(pos)
    assert all(q["minute"]==39 and q["day"]==state["day"] for q in quotes.values())
    assert sum(slots.values())<=budget+1e-6
    q = quotes[MISSING]
    need = float(lot(q["reference"],q["close"])["cost"])
    order = state["orders"].get("41/"+MISSING)
    return dict(day=state["day"],extra=pos.get(EXTRA,0),cash=cash,held=held,room=budget,
                extra_price=quotes[EXTRA]["close"],equal=max(slots.values())-min(slots.values())<1e-6,
                remaining=len(slots),slot=slots.get(MISSING,0.),cost=need,volume=q["volume"],
                submit=order["qty"] if order else 0,owned=pos.get(MISSING,0))


def trace(m,rule,cash):
    rows = {}
    saved = {}
    contexts = {}
    with TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp)/"account.db"
        frames = simulate(path,m,rule,FIRST,capital=cash,through=EXIT)
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            for cmd,payload,sha in db.execute("SELECT command,payload,checksum FROM events ORDER BY seq"):
                assert sha==digest(cmd+"\n"+payload)
                raw = json.loads(cmd)
                if raw.get("command")!="minute" or raw["args"]["minute"]!=41:
                    continue
                state = json.loads(payload)
                day = state["day"]
                if day==EXIT:
                    continue
                assert saved.setdefault(day,sha)==sha
                rows[day] = decompose(state,raw["args"]["quotes"])
                contexts[day] = (state,raw["args"]["quotes"])
    daily = frames["daily"]
    assert list(rows)==daily.day.tolist()[:-1] and len(rows)==12
    fills = frames["fills"]
    buys = fills[fills.qty>0].copy()
    buys["day"] = buys.date.dt.strftime("%Y-%m-%d")
    buys["spent"] = buys.qty*buys.price+buys.fee
    amounts = buys[buys.code==MISSING].groupby("day").qty.sum()
    table = pd.DataFrame(rows.values()).set_index("day")
    table["bought"] = amounts.reindex(table.index,fill_value=0)
    table["available"] = table.owned+table.bought
    assert (table.available==0).sum()==daily.missing.sum()-24
    return table,buys,contexts


def explain(m,rule):
    small = opening("original","sell")
    large = opening("original","strict")
    a,first,_ = trace(m,rule,small)
    b,second,contexts = trace(m,rule,large)
    assert first[first.day==FIRST].code.tolist()==second[second.day==FIRST].code.tolist()
    assert first[first.code!=EXTRA].query("day==@FIRST").reset_index(drop=True).equals(
           second[second.code!=EXTRA].query("day==@FIRST").reset_index(drop=True))
    change = second.loc[second.code==EXTRA,"spent"].sum()-first.loc[first.code==EXTRA,"spent"].sum()
    assert first.loc[first.code==EXTRA,"day"].eq(FIRST).all() and second.loc[second.code==EXTRA,"day"].eq(FIRST).all()
    cross = a[a.bought>0].index[0]
    detail = a.join(b,lsuffix="_small",rsuffix="_large")
    detail["change_spent"] = change
    detail["change_initial"] = large-small
    detail["change_mark"] = (b.extra-a.extra)*a.extra_price
    detail["removed_extra_slot"] = float("nan")
    for day in detail.loc[:cross].index[1:]:
        x = a.loc[day]
        y = b.loc[day]
        assert y.extra-x.extra==100 and y.extra_price==x.extra_price and x.remaining==y.remaining==3
        assert abs(y.cash-x.cash-(large-small-change))<1e-6
        assert abs(y.held-x.held-detail.loc[day,"change_mark"])<1e-6
        assert x.equal and y.equal and abs(x.slot-x.room/3)<1e-6 and abs(y.slot-y.room/3)<1e-6
        detail.loc[day,"removed_extra_slot"] = remove_lot(*contexts[day],m.codes,change)
    detail["first_fill_small"] = detail.index==cross
    return detail.reset_index().assign(rule=rule,small=small,large=large)


def batch(pool):
    m = load(pool,OUT).market
    ref = read(ROOT/"v216","summary")
    targets = ref.loc[ref.pool==pool,"threshold"].unique()
    assert len(targets)==1
    checks = [swap(m,rule,cash,OUT) for rule in RULES for cash in sides(targets[0])]
    assert all(r[0]["threshold"]==targets[0] for r in checks)
    if pool=="turn7":
        detail = pd.concat([explain(m,r) for r in RULES],ignore_index=True)
        detail.to_csv(OUT/"carry.csv",index=False)
    return checks


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=2) as workers:
        checks = [x for group in workers.map(batch,POOLS) for x in group]
    table = pd.DataFrame([x[0] for x in checks])
    table.to_csv(OUT/"summary.csv",index=False)
    pd.concat([x[1] for x in checks],ignore_index=True).to_csv(OUT/"slots.csv",index=False)
    print(table[["pool","rule","cash","threshold","equal","short","bought","missing","pnl","end_pnl"]].to_string(index=False))
