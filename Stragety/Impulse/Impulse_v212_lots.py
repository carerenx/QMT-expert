# 离线核验 python Stragety/Impulse/Impulse_v212_lots.py。无交易入口，见V212.md。
# V211年额池7月27日急跌，高波动五股持12日，先半预算、三日后确认才追加。买价上浮1%、
# 参考价上限9.5%，参与率1%，按整百股。按7月26日实际模拟现金重新建账，复核每个缺席股日。
from contextlib import closing
from decimal import Decimal,ROUND_FLOOR
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd
from formation_window_core import market
from main_data import ROOT
from order_journal import digest
from paired_replay_core import simulate

OUT = ROOT/"v212"
FIRST = "2021-07-27"
END = "2021-08-12"


def cost(limit):
    gross = limit*100
    need = gross*Decimal("1.00152")+max(Decimal(5),gross*Decimal(".0003"))
    buffer = (need*102).to_integral_value(rounding=ROUND_FLOOR)/100+Decimal(".01")
    return need,buffer


def verify(path,rule):
    checks = []
    saved = {}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        rows = db.execute("SELECT command,payload,checksum FROM events ORDER BY seq")
        for cmd,payload,sha in rows:
            assert sha==digest(cmd+"\n"+payload)
            raw = json.loads(cmd)
            if raw.get("command")!="minute" or raw["args"]["minute"]!=41:
                continue
            state = json.loads(payload)
            if state["day"]==END:
                continue
            if state["day"] in saved:
                assert sha==saved[state["day"]]
                continue
            saved[state["day"]] = sha
            assert not state["halt"] and state["mode"]=="dip"
            if state["remaining"]<9:
                assert state["recovery"]["confirmed"] is False
            for c,slot in state["initial_budget"].items():
                q = raw["args"]["quotes"][c]
                assert q["minute"]==39
                cap = min(Decimal(str(q["reference"]))*Decimal("1.095"),Decimal(str(q["close"]))*Decimal("1.01"))
                limit = cap.quantize(Decimal(".01"),rounding=ROUND_FLOOR)
                need,buffer = cost(limit)
                order = state["orders"].get("41/"+c)
                checks.append(dict(rule=rule,day=state["day"],code=c,volume=q["volume"],limit=limit,
                                   budget=slot,cost=need,buffer=buffer,affordable=Decimal(str(slot))>=need,
                                   enough_volume=q["volume"]>=10000,exhausted=c in state.get("exhausted",[]),
                                   submit=order["qty"] if order else 0))
    return pd.DataFrame(checks)


def replay(m,rule):
    src = ROOT/"v211/turnover"/rule
    ledger = pd.read_csv(src/"daily.csv",index_col="day",float_precision="round_trip")
    previous = ledger.loc["2021-07-26"]
    assert previous.targets==previous.due==previous.stranded==0 and previous.nav==previous.cash
    with TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp)/"account.db"
        frames = simulate(path,m,rule,FIRST,capital=float(previous.cash),through=END)
        checks = verify(path,rule)
    for name,frame in frames.items():
        ref = pd.read_csv(src/(name+".csv"),dtype={"code":str},keep_default_na=False)
        label = "date" if "date" in ref else "day"
        if label=="date":
            frame.date = frame.date.dt.strftime("%Y-%m-%d")
        period = ref.loc[ref[label].between(FIRST,END)].reset_index(drop=True)
        pd.testing.assert_frame_equal(frame,period,check_dtype=False,rtol=0,atol=1e-6)
    daily = frames["daily"].set_index("day")
    buys = frames["fills"].query("qty>0").groupby("code").date.min()
    checks["missed"] = [c not in buys.index or d<buys[c] for c,d in zip(checks.code,checks.day,strict=True)]
    assert checks.groupby("day").missed.sum().to_dict()==daily.loc[:'2021-08-11'].missing.to_dict()
    assert len(daily)==13 and checks.missed.sum()==25
    first = checks[checks.day==FIRST]
    print(rule,previous.cash,first.budget.sum(),first.cost.sum(),first.buffer.sum())
    return checks


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    (OUT/"turnover").mkdir(exist_ok=True,parents=True)
    m,cache,marks,grid = market("turnover",OUT)
    all_checks = pd.concat([replay(m,r) for r in ("strict","sell")])
    all_checks.to_csv(OUT/"checks.csv",index=False)
    print(all_checks.groupby(["rule","missed","affordable","enough_volume","exhausted"]).size())
