# 离线诊断 python Stragety/Impulse/Impulse_v188_halt.py。隔离账本只读复核，无实盘入口，见V188.md。
# 仅复现原历史对照，旧账本未限制新增股份上市日期。修正路径见V193.md。
# 宽基十日跌超4%优先高波动五股12日，三日涨超2.5%选滞后动量五股3日。急跌先半预算，第三日反弹
# 双起点确认才第四日追加。执行报价与十点参考价冲突则停，独立重算已有模拟委托的明细与余额，不重启。
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS
from halt_review_core import PREFIX,failed,replay
from main_data import ROOT
from omission_core import load
from order_guard import active
from order_journal import digest
from paired_replay_core import simulate

OUT = ROOT/"v188"


def sessions(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        batches = []
        last = None
        for i,row in enumerate(db.execute("SELECT seq,command,payload,checksum FROM events ORDER BY seq"),1):
            seq,raw,payload,checksum = row
            assert seq==i and digest(raw+"\n"+payload)==checksum
            state = json.loads(payload)
            command = json.loads(raw)
            assert not state["halt"]
            if command.get("command")=="roll":
                assert not batches
                opening = state
            elif command.get("command")=="minute":
                if state["minute"]==last["minute"]:
                    assert state==last
                elif command["args"]["reports"]:
                    assert last["minute"]+1==state["minute"]
                    batches.append((last,command,state))
            elif command.get("command")=="seal" and batches:
                yield opening,batches
                batches = []
            last = state
        assert not batches


def snapshot(opening,until,fills):
    cash = opening["cash"]
    pos = opening["positions"].copy()
    sellable = opening["sellable"].copy()
    known = {}
    for item in fills:
        if item.start>=until:
            continue
        code = item.code
        pos[code] = pos.get(code,0)+item.qty
        if item.qty<0:
            sellable[code] += item.qty
            if not sellable[code]:
                del sellable[code]
        if not pos[code]:
            del pos[code]
        cash -= item.qty*item.price+item.fee
        key = f"{item.start}/{code}"
        known[f"{key}/{item.minute}"] = [key,abs(item.qty),item.price,item.fee]
    return dict(cash=cash,positions=pos,sellable=sellable,open_keys=[]),known


def examine(m,opening,records,legs):
    day = opening["day"]
    for index,values in enumerate(records):
        before,command,after = values
        bad = deepcopy(command)
        t = bad["args"]["minute"]
        old = before["orders"]
        quotes = bad["args"]["quotes"]
        code = sorted(quotes)[0]
        quotes[code]["reference"] += .01
        key = failed(before,m.codes,bad,PREFIX+code)
        observed = replay(before,bad,key)
        assert observed["locked"] and observed["status"] in ("pending","no_snapshot")
        for name in ("cash","positions","sellable","fills"):
            assert observed[name]==after[name]
        assert observed["pending"]==sorted(set(active(after))&set(old))
        assert observed["terminal"]=={k:after["orders"][k]["final"] for k in old}
        late = [event for _,future,_ in records[index+1:] for event in future["args"]["reports"]
                if event["args"][0] in old]
        independent,known = snapshot(opening,t,legs)
        details = dict(incident=key,day=day,reports=late,snapshot=independent)
        checked = replay(before,bad,key,details)
        assert checked["status"]=="matched" and checked["locked"] and not checked["pending"]
        assert set(checked["fills"])==set(known)
        for trade,receipt in checked["fills"].items():
            expected = known[trade]
            assert receipt[:2]==expected[:2] and max(abs(x-y) for x,y in zip(receipt[2:],expected[2:]))<1e-7
        assert set(checked["terminal"])==set(old)
        yield dict(day=day,minute=t,mode=opening["mode"],code=code,existing=len(old),
                   reports=len(command["args"]["reports"]),in_batch=len(observed["fills"])-len(before["fills"]),
                   pending=len(observed["pending"]),later=len(late),old_cash=before["cash"],last_cash=checked["cash"],
                   outstanding_fills=len(checked["fills"])-len(observed["fills"]),
                   balance_change=checked["cash"]-before["cash"],status=checked["status"])


def run(pool):
    m = load(pool,OUT).market
    result = []
    for rule in ("strict","sell"):
        reference = ROOT/"v177"/pool/rule
        fills = defaultdict(list)
        for row in pd.read_csv(reference/"fills.csv",dtype={"code":str}).itertuples():
            fills[row.date].append(row)
        expected = pd.read_csv(reference/"minutes.csv")
        with TemporaryDirectory(dir=OUT/"checks"/pool) as tmp:
            path = Path(tmp)/"halt.db"
            account = simulate(path,m,rule,"2021-01-06",listing_policy="legacy")
            for name,frame in account.items():
                check = pd.read_csv(reference/(name+".csv"),dtype={"code":str},keep_default_na=False)
                if "date" in frame:
                    frame["date"] = frame.date.dt.strftime("%Y-%m-%d")
                pd.testing.assert_frame_equal(frame,check,rtol=0,atol=1e-7,check_dtype=False)
            rows = []
            for opening,records in sessions(path):
                rows.extend(examine(m,opening,records,fills[opening["day"]]))
        observed = pd.DataFrame(rows)
        assert observed.reports.sum()==expected.callbacks.sum()
        assert observed.in_batch.sum()==expected.fills.sum()
        assert not observed.duplicated(["day","minute"]).any()
        result.append(observed.assign(pool=pool,rule=rule))
        print(pool,rule,len(observed),flush=True)
    frame = pd.concat(result,ignore_index=True)
    frame.to_csv(OUT/"checks"/pool/"review.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    data = pd.concat([pd.read_csv(OUT/"checks"/p/"review.csv",dtype={"code":str}) for p in POOLS],ignore_index=True)
    assert data.status.eq("matched").all() and data.reports.sum()==20309 and data.in_batch.sum()==9955
    data.to_csv(OUT/"review.csv",index=False)
    print(data.groupby("rule").agg(points=("day","size"),reports=("reports","sum"),fills=("in_batch","sum")))
