# 离线诊断 python Stragety/Impulse/Impulse_v191_reference.py。见V191.md，无交易入口。
# 十点ETF十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。3至90元、有量、
# 涨跌绝对值低于9.3%、20日成交额中位至少1亿元。仅核对参考价与未调整输入对原目标的影响。
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal,ROUND_HALF_UP
from math import floor
import numpy as np
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from observation_core import VERSION,observe
from omission_core import load
from paired_replay_core import quotes_at

OUT = ROOT/"v191"
RULES = ("strict","sell")
MODES = ("stock","fund","both","history")


def balances(m,rule):
    root = ROOT/"v177"/m.pool/rule
    days = pd.read_csv(root/"daily.csv")
    trades = pd.read_csv(root/"fills.csv",dtype={"code":str})
    legs = defaultdict(list)
    for r in trades.itertuples():
        legs[r.date].append(r)
    before = {}
    pos = {}
    pending = defaultdict(float)
    cash = 50000.
    for record in days.itertuples():
        day = record.day
        i = m.days.get_loc(day)
        before[day] = set(pos)
        for c,n in pos.items():
            j = m.codes.index(c)
            pending[i+5] += n*m.div[i,j]
            pos[c] = floor(n*m.split[i,j]+1e-8)
        cash += pending.pop(i,0.)
        for leg in legs.pop(day,[]):
            pos[leg.code] = pos.get(leg.code,0)+leg.qty
            assert pos[leg.code]>=0
            cash -= leg.qty*leg.price+leg.fee
            if not pos[leg.code]:
                del pos[leg.code]
        assets = sum(n*m.close[i,m.codes.index(c)] for c,n in pos.items())
        assert abs(cash-record.cash)<1e-5 and abs(sum(pending.values())-record.due)<1e-5
        assert abs(cash+assets+record.due-record.nav)<1e-5
    assert not legs and len(before)==1353
    return before


def rounded(x,j):
    precision = ".01" if j else ".001"
    return Decimal(str(x)).quantize(Decimal(precision),rounding=ROUND_HALF_UP)


def compare(data,q,previous,history,expected,variant):
    candidate = q.copy()
    reference = q["reference"].copy()
    prior = data["prior"].copy()
    if variant in ("fund","both"):
        reference[0] = previous[0]
    if variant in ("stock","both"):
        reference[1:] = previous[1:]
    if variant=="history":
        ref = prior["reference"].copy()
        ref[:,1:] = history[:,1:]
        prior["reference"] = ref
    candidate["reference"] = reference
    try:
        state = observe(**dict(data,prior=prior),quote=candidate)["state"]
    except ValueError as exc:
        if str(exc)!="review large price move or reference":
            raise
        return "reject",[]
    if state==expected:
        return "same",state["targets"]
    return ("direction" if state["mode"]!=expected["mode"] else
            "members" if set(state["targets"])!=set(expected["targets"]) else "order"),state["targets"]


def run(pool):
    m = load(pool,OUT).market
    dest = OUT/"checks"/pool
    previous = {rule:balances(m,rule) for rule in RULES}
    expected = pd.read_csv(ROOT/"v177"/pool/"strict/minutes.csv",index_col="day",keep_default_na=False)
    days = m.days.strftime("%Y-%m-%d").tolist()
    start = days.index("2021-01-06")
    amounts = m.amount.to_numpy()
    state = dict(date=days[start-1],codes=m.codes,mode="cash",targets=[],version=VERSION,remaining=0)
    ledger = []
    details = []
    for i in range(start,len(days)):
        day = days[i]
        prior = dict(dates=days[i-20:i],codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                     turnover=amounts[i-20:i])
        data = dict(codes=m.codes,sessions=days[i-20:i+1],prior=prior,state=state)
        q = quotes_at(m,i)["minute"]
        outcome = observe(**data,quote=q)
        actual = outcome["state"]
        assert actual["targets"]==expected.at[day,"picks"].split()
        assert actual["mode"]==expected.at[day,"mode"] and actual["remaining"]==expected.at[day,"left"]
        fresh = outcome["action"]=="evaluate"
        fired = fresh and bool(actual["targets"])
        idx = np.flatnonzero(m.reference[i]!=m.close[i-1])
        changed = {m.codes[j] for j in idx}
        visible = set()
        for j in idx:
            c = m.codes[j]
            ref = m.reference[i,j]
            prior_px = m.close[i-1,j]
            if rounded(ref,j)!=rounded(prior_px,j):
                visible.add(c)
            assert m.div[i,j]!=0 or m.split[i,j]!=1
            details.append(dict(pool=pool,day=day,code=c,prior=prior_px,reference=ref,visible=c in visible,
                                split=m.split[i,j],model_dividend=m.div[i,j],old_target=c in state["targets"],
                                target=c in actual["targets"],strict=c in previous["strict"][day],
                                sell=c in previous["sell"][day],fresh=fresh,fired=fired))
        row = dict(pool=pool,day=day,fresh=fresh,fired=fired,mode=actual["mode"],left=actual["remaining"],
                   picks=" ".join(actual["targets"]),changed=len(changed),visible=len(visible),
                   etf=m.codes[0] in changed,stocks=len(changed-set(m.codes[:1])),
                   old_target=bool(changed.intersection(state["targets"])),
                   target=bool(changed.intersection(actual["targets"])),
                   strict=bool(changed&previous["strict"][day]),sell=bool(changed&previous["sell"][day]),
                   third=actual["mode"]=="dip" and actual["remaining"]>=9)
        for variant in MODES:
            status,targets = compare(data,q,m.close[i-1].tolist(),m.close[i-21:i-1],actual,variant)
            row[variant] = status
            row[variant+"_picks"] = " ".join(targets)
        ledger.append(row)
        state = actual
    frame = pd.DataFrame(ledger)
    assert len(frame)==1353 and frame.fired.sum()==60 and frame.fresh.sum()==1031
    assert frame.changed.sum()==len(details) and frame["third"].sum()==69
    assert frame.loc[frame.changed.eq(0),["stock","fund","both"]].eq("same").all().all()
    frame.to_csv(dest/"daily.csv",index=False)
    pd.DataFrame(details).to_csv(dest/"actions.csv",index=False)
    print(pool,len(details),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("daily","actions"):
        dfs = [pd.read_csv(OUT/"checks"/p/(name+".csv"),dtype={"code":str},keep_default_na=False,
                           float_precision="round_trip") for p in POOLS]
        result = pd.concat(dfs,ignore_index=True)
        result.to_csv(OUT/(name+".csv"),index=False)
    rows = []
    for frame in dfs:
        pool = frame.pool.iloc[0]
        daily = pd.read_csv(OUT/"checks"/pool/"daily.csv",keep_default_na=False)
        affected = daily[daily.changed>0]
        intervals = daily.changed.rolling(4).sum().dropna()
        assert len(intervals)==1350
        rows.append(dict(pool=pool,first=affected.day.iloc[0],requests=len(frame),days=len(affected),
                         visible=(daily.visible>0).sum(),triggers=affected.fired.sum(),windows=intervals.eq(0).sum(),
                         previous=affected.old_target.sum(),targets=affected.target.sum(),decision=affected.fresh.sum(),
                         strict=affected.strict.sum(),sell=affected.sell.sum(),three=affected.third.sum()))
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT/"summary.csv",index=False)
    print(summary.to_string(index=False))
