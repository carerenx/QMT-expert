# 离线核验 python Stragety/Impulse/Impulse_v183_archive.py。仅重放无交易观察，见V183.md。
# 10点宽基十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。3至90元、量正、
# 绝对涨跌低于9.3%、20日成交额中位至少1亿。双价和上下界一致且无目标才允许封账，出现目标即停。
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd

from archive_input_core import DAYS,archives,closing_bars,morning,seed,verify_inputs
from clock_recovery_core import LEFT,step
from close_chain import clock_grid,read
from order_journal import apply,initialize
from paired_journal_core import history_at
from quotes94 import CODES,load
from snapshot115 import RAW

OUT = RAW.parents[1]/"v183"
EMPTY = dict(cash=50000.,positions={},sellable={},open_keys=[])


def idle(state):
    assert state["mode"]=="cash" and state["remaining"]==0 and not state["targets"]
    assert state["cash"]==50000. and not state["orders"] and not state["positions"] and not state["claims"]
    assert not state["halt"] and state["finished"]


def replay(path,anchors):
    bars = seed()
    last = bars[-1]["day"]
    initialize(path,calendar=[last]+DAYS,universe=CODES,budget_policy="limited",stepped=True,
               day=last,cash=50000.,positions={},targets=[],stress=True,paired_history=bars)
    previous = bars[-1]["close"]
    rows = []
    for day in DAYS:
        early,_,label = archives(day)
        quotes = morning(day,previous)
        q = quotes["minute"]
        f = quotes["five"]
        account = dict(EMPTY,day=day)
        opened = apply(path,last,"roll",account=account,actions={},quotes=quotes)
        idle(opened["state"])
        pair = closing_bars(day,previous)
        sealed = apply(path,day,"seal",bars=pair,**EMPTY)
        state = sealed["state"]
        assert sealed["matched"] and state["sealed"] and not sealed["unsettled"]
        assert sealed==apply(path,day,"seal",bars=pair,**EMPTY)
        idle(state)
        with closing(sqlite3.connect(path)) as db:
            history = history_at(db,state,CODES)
        if day in anchors:
            item = anchors[day]
            assert history==item["prior"]
            for k in ("mode","remaining","targets"):
                assert state[k]==item["state"][k]
        different = sum(x!=y for x,y in zip(q["close"],f["close"],strict=True))
        if label=="retrospective":
            row = anchors[DAYS[-1]]["rows"][DAYS.index(day)-2]
            assert row["day"]==day and row["mode"]==state["mode"] and row["same"]==106-different
        else:
            result = json.loads((early/"result.json").read_bytes())
            assert result["agreed"] and result["equal_prices"]==106-different
        rows.append(dict(day=day,source=label,minute=q["close"][0],five=f["close"][0],different=different,
                         mode=state["mode"],orders=len(state["orders"]),cash=state["cash"],
                         matched_anchor=day in anchors,closing_digest=state["paired"][-1]))
        last = day
        previous = history["close"][-1]
    return pd.DataFrame(rows)


def bounds(receipts):
    etf = CODES[0]
    daily = read(RAW,etf,"daily")[-21:]
    cross = read(RAW,etf,"cross")[-21:]
    days = [r[0] for r in daily]
    assert len(days)==21 and days==sorted(set(days))==[r["day"] for r in cross]
    assert days[:-5]==[r[0] for r in load(etf,"daily")[-16:]] and days[-5:]==DAYS
    assert all(len(r)==6 and Decimal(r[2])==Decimal(c["close"])>0 for r,c in zip(daily,cross,strict=True))
    five = json.loads((RAW/f"{etf}_five.json").read_bytes())
    minute = {r["date"]:r for r in load(etf,"minute")}
    old = [Decimal(r[2]) for r in daily]
    full = LEFT
    missed = LEFT
    rows = []
    for i in range(10,len(days)):
        day = days[i]
        data = [r for r in five if r["day"].startswith(day+" ")]
        expected = [day+" "+x[:2]+":"+x[2:]+":00" for x in clock_grid()[5::5]]
        assert len(expected)==48 and [r["day"] for r in data]==expected and Decimal(data[-1]["close"])==old[i]
        bar = data[5]
        assert bar["day"]==day+" 10:00:00" and int(bar["volume"])>0
        low = Decimal(bar["low"])
        high = Decimal(bar["high"])
        assert 0<low<=Decimal(bar["close"])<=high
        key = day.replace("-","")
        observed = None
        if key in minute:
            assert Decimal(minute[key]["prec"])==old[i-1]
            values = [r.split()[1] for r in minute[key]["data"] if r.startswith("1000 ")]
            assert len(values)==1
            observed = Decimal(values[0])
        if day in DAYS:
            saved = receipts[receipts.day==day].iloc[0]
            observed = Decimal(str(saved.minute))
            assert Decimal(str(saved.five))==Decimal(bar["close"])
        if observed is not None:
            assert observed>0
            low = min(low,observed)
            high = max(high,observed)
        dip = low/old[i-10]-1
        jump = high/old[i-3]-1
        mode = "cash" if dip>Decimal("-.04") and jump<Decimal(".025") else "unknown"
        full = step(full,mode)
        missed = step(missed,"unknown" if day in DAYS[2:] else mode)
        rows.append(dict(day=day,quote=observed,low=low,high=high,worst_long=float(dip),best_short=float(jump),
                         assessment=mode,with_archive=" ".join(map(str,sorted(full))),
                         without_last_three=" ".join(map(str,sorted(missed)))))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    results = verify_inputs()
    OUT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        receipts = replay(Path(tmp)/"observer.db",results)
    checks = bounds(receipts)
    print(receipts.iloc[:,:9].to_string(index=False))
    print(checks.to_string(index=False))
    receipts.to_csv(OUT/"receipts.csv",index=False)
    checks.to_csv(OUT/"bounds.csv",index=False)
