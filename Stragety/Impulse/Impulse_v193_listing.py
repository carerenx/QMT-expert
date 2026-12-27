# 离线回放 python Stragety/Impulse/Impulse_v193_listing.py。复核见V193.md，无实盘入口。
# 10点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。3至90元、
# 有量、绝对涨跌低于9.3%、20日成交额中位至少1亿元。急跌先半仓，三日确认后第四日追加。
# 普通新买限25%，纯退出最多60分钟。新增股份按实施公告上市日释放，未核实则中止。
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import load
from order_journal import digest
from paired_replay_core import simulate

OUT = ROOT/"v193"


def audit(path,pool,rule):
    events = []
    locks = {}
    holdings = {}
    days = 0
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for i,row in enumerate(db.execute("SELECT * FROM events ORDER BY seq"),1):
            seq,raw,payload,checksum = row
            assert seq==i and digest(raw+"\n"+payload)==checksum
            state = json.loads(payload)
            command = json.loads(raw)
            assert not state["halt"] and state["listing_policy"]=="verified"
            day = state["day"]
            kind = command.get("command")
            if kind=="roll":
                days += 1
                opening = holdings.copy()
                for c,item in command["args"]["actions"].items():
                    if item["split"]==1:
                        continue
                    before = opening[c]
                    # Independent integer check against the three implementation notices in V193.md.
                    units = {("600570","2022-08-18"):3,("002881","2022-06-10"):3,("002030","2021-05-19"):6}[c,day]
                    added = before*units//10
                    assert added*10==before*units
                    opening[c] += added
                    first = "2022-08-19" if c=="600570" else day
                    if day<first:
                        locks[c] = (first,added)
                    events.append(dict(pool=pool,rule=rule,day=day,code=c,base=before,added=added,
                                       total=opening[c],first=first,sellable=state["sellable"][c]))
                locks = {c:v for c,v in locks.items() if v[0]>day}
                assert state["positions"]==opening
                allowed = {c:n-locks.get(c,("",0))[1] for c,n in opening.items()}
            if kind:
                assert {c:v["qty"] for c,v in state["locks"].items()}=={c:v[1] for c,v in locks.items()}
                remaining = allowed.copy()
                for order in state["orders"].values():
                    if order["side"]<0:
                        code = order["code"]
                        assert order["qty"]<=remaining[code]
                        remaining[code] -= order["filled"]
                assert {c:n for c,n in remaining.items() if n}==state["sellable"]
            if kind=="seal":
                assert state["sealed"]
                holdings = state["positions"]
                assert all(holdings[c]>=n for c,(_,n) in locks.items())
    assert days==1353 and len(events)==1 and not locks
    return events[0]


def run(pool):
    m = load(pool,OUT).market
    rows = []
    for rule in ("strict","sell"):
        dest = OUT/pool/rule
        dest.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=dest) as tmp:
            path = Path(tmp)/"account.db"
            frames = simulate(path,m,rule,"2021-01-06")
            for name,frame in frames.items():
                frame.to_csv(dest/(name+".csv"),index=False)
            row = audit(path,pool,rule)
        rows.append(row)
        print(row,flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([r for results in workers.map(run,POOLS) for r in results])
    assert len(table)==10 and table.code.value_counts().to_dict()=={"600570":6,"002030":2,"002881":2}
    table.to_csv(OUT/"listings.csv",index=False)
