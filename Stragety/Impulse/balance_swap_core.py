"""Audit a flat restart and its first budget for V216. Offline only."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import pandas as pd

from capital_window_core import CUT,folder
from lot_affordability_core import evaluate,lot
from main_data import ROOT
from order_journal import digest
from paired_replay_core import simulate

PREVIOUS = "2026-06-08"
FIRST = "2026-06-09"
EXIT = "2026-06-26"


def suffix(pool,rule):
    return folder(ROOT/"v213",pool,rule,30000,"2026")


def read(src,key):
    return pd.read_csv(src/(key+".csv"),keep_default_na=False,dtype={"code":str},float_precision="round_trip")


def available(daily,log):
    row = daily.loc[PREVIOUS]
    last = log.loc[PREVIOUS]
    assert row.targets==row.stranded==row.due==row.missing==row.waiting==0
    assert row.cash==row.nav>0 and last["mode"]=="cash" and last.left==0 and not last.picks
    assert daily.index.equals(log.index) and daily.index[daily.index.get_loc(PREVIOUS)+1]==FIRST
    assert log.loc[FIRST,"mode"]=="dip" and log.loc[FIRST,"left"]==11
    return row.cash


def opening(pool,rule):
    src = suffix(pool,rule)
    return available(read(src,"daily").set_index("day"),read(src,"minutes").set_index("day"))


def verify(frames,src):
    assert set(frames)=={"daily","minutes","orders","fills"}
    for k,frame in frames.items():
        ref = read(src,k)
        key = "date" if "date" in ref else "day"
        if key=="date":
            frame = frame.assign(date=frame.date.dt.strftime("%Y-%m-%d"))
        expected = ref.loc[ref[key].between(FIRST,CUT)].reset_index(drop=True)
        pd.testing.assert_frame_equal(frame,expected,check_dtype=False,check_exact=True)


def first_budget(path,cash):
    signature = None
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for cmd,payload,sha in db.execute("SELECT command,payload,checksum FROM events ORDER BY seq"):
            assert digest(cmd+"\n"+payload)==sha
            raw = json.loads(cmd)
            if raw.get("command")!="minute" or raw["args"]["minute"]!=41:
                continue
            state = json.loads(payload)
            if state["day"]!=FIRST:
                break
            if signature is not None:
                assert signature==sha
                continue
            signature = sha
            assert not state["halt"] and state["mode"]=="dip" and state["remaining"]==11
            assert not state["opening"] and state["cash"]==cash
            entries = state["initial_budget"]
            quotes = raw["args"]["quotes"]
            refs = {c:q["reference"] for c,q in quotes.items()}
            px = {c:q["close"] for c,q in quotes.items()}
            estimate = evaluate("dip",float(cash),list(entries),refs,px)
            detail = []
            for c,slot in entries.items():
                q = quotes[c]
                assert q["day"]==FIRST and q["minute"]==39 and q["volume"]>=10000
                order = state["orders"].get("41/"+c)
                amount = lot(refs[c],px[c])
                cost = float(amount["cost"])
                detail.append(dict(code=c,budget=slot,volume=q["volume"],limit=float(amount["limit"]),
                                   cost=cost,reserve=float(amount["reserve"]),short=slot<cost-1e-8,
                                   submit=order["qty"] if order else 0))
    assert signature and sum(r["budget"] for r in detail)<=cash/2+1e-6
    return estimate,pd.DataFrame(detail)


def swap(m,rule,cash,out,baseline=False):
    src = suffix(m.pool,rule)
    with TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)/"account.db"
        frames = simulate(path,m,rule,FIRST,capital=cash,through=CUT)
        estimate,detail = first_budget(path,cash)
    if baseline:
        assert cash==opening(m.pool,rule)
        verify(frames,src)
    log = frames["minutes"].set_index("day")
    daily = frames["daily"].set_index("day")
    locked = read(src,"minutes").set_index("day").loc[FIRST:CUT]
    cols = ["mode","left","picks","positive","decide","exposure"]
    pd.testing.assert_frame_equal(log[cols],locked[cols])
    assert daily.index.equals(log.index) and daily.index[-1]==CUT
    block = log.loc[:EXIT].iloc[:-1]
    assert block.left.tolist()==list(range(11,-1,-1)) and block.exposure.eq(.5).all()
    assert block.picks.nunique()==1 and block["mode"].eq("dip").all()
    assert set(block.picks.iloc[0].split())==set(detail.code)
    for d in (EXIT,CUT):
        row = daily.loc[d]
        assert row.nav==row.cash+row.due and row.targets==row.stranded==0 and row.due>=0
    assert daily.loc[CUT,"due"]==0
    fills = frames["fills"]
    buys = fills.loc[fills.date.between(FIRST,block.index[-1])]
    assert (buys.qty>0).all() and set(buys.code)<=set(detail.code)
    lots = buys.loc[buys.date==FIRST].groupby("code").qty.sum()
    detail["bought"] = detail.code.map(lots).fillna(0).astype(int)
    initial = buys.groupby("code").date.min()
    detail["absent"] = [len(block) if c not in initial else block.index.get_loc(str(initial[c].date()))
                        for c in detail.code]
    missing = daily.loc[block.index,"missing"]
    assert missing.sum()==detail.absent.sum() and missing.iloc[0]==detail.bought.eq(0).sum()
    keys = dict(pool=m.pool,rule=rule,cash=cash,baseline=baseline)
    metrics = dict(**keys,threshold=estimate["threshold"],buffer=estimate["reserve"],cost=estimate["cost"],
                   equal=detail.budget.max()-detail.budget.min()<1e-6,short=detail.short.sum(),
                   bought=detail.bought.gt(0).sum(),missing=missing.sum(),all_missing=daily.missing.sum(),
                   exit_cash=daily.loc[EXIT,"cash"],exit_due=daily.loc[EXIT,"due"],pnl=daily.loc[EXIT,"nav"]-cash,
                   end_cash=daily.loc[CUT,"cash"],end_pnl=daily.loc[CUT,"cash"]-cash)
    return metrics,detail.assign(**keys)
