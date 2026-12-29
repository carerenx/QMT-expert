# -*- coding: utf-8 -*-
# 仅离线压力测试 python Stragety/Impulse/Impulse_v263_missed.py。无交易入口，详见V263.md。
# 复核原105，十点510300十日跌超4%选高波动五只持12日半仓，前三日修复则第四日加仓。
# 否则三日涨超2.5%选滞后动量五只持3日。20日成交额中位至少1亿，3<价<90，有量且绝对涨跌<9.3%。
# 模拟09:33无提示而漏查整轮，原日历不变。五万元，1%分钟量，纯退出至60分钟。
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
import pandas as pd

from annual_path_core import START
from block_reset_core import CAPITAL, CUTOFF, settled
from execution_review_core import folder, get, verify
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from observation_core import require
from paper_session_core import generate
from selection_core import assemble_pool, calendar, market_cache

HERE = Path(__file__).resolve().parent
OUT = ROOT/"v263"
CASES = {"baseline": set(), "skip_jump": {"jump"}, "skip_dip": {"dip"}, "skip_both": {"dip", "jump"}}


def planned(log, events, omit):
    require(omit <= {"dip", "jump"}, "invalid scenario")
    require(log.day.is_unique and log.day.is_monotonic_increasing and events.index.is_unique, "duplicates")
    plan = {}
    lost = []
    starts = []
    remaining = 0
    event = None
    skipping = False
    for row in log.itertuples():
        day = row.day
        if not remaining:
            if row.mode == "cash":
                require(row.left == 0 and not row.picks, "invalid cash day")
                plan[day] = dict(mode="cash", targets=[], event=None)
                continue
            require(row.mode in ("dip", "jump") and day in events.index, "unknown entry")
            info = events.loc[day]
            require((info.actual, info.targets) == (row.mode, row.picks), "wrong signal or stocks")
            require(info.forecast in ("cash", row.mode), "unexpected opposite case")
            skipping = row.mode in omit and info.forecast == "cash"
            remaining = 12 if row.mode == "dip" else 3
            event = day
            starts.append(day)
            if skipping:
                lost.append(day)
        require(row.left == remaining-1 and row.mode == events.at[event, "actual"]
                and row.picks == events.at[event, "targets"] and len(set(row.picks.split())) == 5,
                "holding path mismatch")
        plan[day] = dict(mode="cash", targets=[], event=None) if skipping else dict(
            mode=row.mode, targets=row.picks.split(), event=event)
        remaining -= 1
    require(not remaining and starts == list(events.index), "incomplete round or unpaired signal")
    return plan, lost


def account(rule, name, log, events, m, cache, marks, grid):
    plan = planned(log, events, CASES[name])
    schedule = plan[0]
    skipped = plan[1]
    require(len(skipped) == {"baseline": 0, "skip_jump": 9, "skip_dip": 2, "skip_both": 11}[name], "miss count")
    # This shared simulator expects the entire local calendar. The unused edges stay in cash.
    dates = m.days[m.days.year >= 2021].strftime("%Y-%m-%d").tolist()
    full = {d: schedule.get(d, dict(mode="cash", targets=[], event=None)) for d in dates}
    dest = OUT/rule/name
    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest) as tmp:
        replay = generate(Path(tmp)/"offline.db", m, full, "limited", capital=CAPITAL,
                          flat_rule=rule, verified_listings=True)
    tables = replay[0]
    raw = tables["daily"]
    edge = raw[~raw.day.between(START, CUTOFF)]
    require(edge.targets.eq(0).all() and edge.stranded.eq(0).all() and edge.due.eq(0).all()
            and edge[edge.day < START].nav.eq(CAPITAL).all(), "boundary not flat")
    daily = raw[raw.day.between(START, CUTOFF)].reset_index(drop=True)
    require(settled(daily.iloc[-1]) and daily.day.tolist() == list(schedule), "settlement")
    tables["daily"] = daily
    counters = replay[1]
    ticks = counters[counters.day.between(START, CUTOFF)].reset_index(drop=True).copy()
    ticks["flat_rule"] = rule
    ticks["picks"] = [" ".join(schedule[d]["targets"]) for d in ticks.day]
    ticks["mode"] = [schedule[d]["mode"] for d in ticks.day]
    tables["minutes"] = ticks
    for key, frame in tables.items():
        if key in ("orders", "fills"):
            require(frame.date.between(START, CUTOFF).all(), "outside window")
        frame.to_csv(dest/(key+".csv"), index=False)
        actual = get(dest, key)
        expected = get(folder("original", rule, 2, 10), key)
        column = "date" if key in ("orders", "fills") else "day"
        before = min(skipped) if skipped else "9999-12-31"
        fields = [k for k in expected if k in actual]
        require(key == "minutes" or fields == list(expected.columns), "lost columns")
        pd.testing.assert_frame_equal(actual.loc[actual[column]<before, fields],
                                      expected.loc[expected[column]<before, fields],
                                      check_dtype=False, rtol=0., atol=1e-7)
    goals = pd.DataFrame([v["targets"] or ["cash"]*5 for v in schedule.values()], index=list(schedule))
    checked = account_window("original", cache, marks, m.days, grid, dest, goals, CAPITAL)
    nav = np.r_[CAPITAL, checked[0]["nav"]]
    np.testing.assert_allclose(nav[241::241], daily.nav, rtol=0., atol=1e-6)
    np.testing.assert_allclose(checked[1].close, daily.nav, rtol=0., atol=1e-6)
    trades = tables["fills"]
    require(not set(trades.loc[trades.qty.gt(0), "date"].dt.strftime("%Y-%m-%d")) -
            {d for d in schedule if schedule[d]["targets"]}, "buy on cash day")
    final = daily.cash.iloc[-1]
    mid = daily[daily.day<"2024-01-01"].nav.iloc[-1]
    years = (pd.Timestamp(CUTOFF)-pd.Timestamp("2021-12-31")).days/365.25
    result = dict(pool="original", rule=rule, age=2, rest=10, scenario=name, skipped=len(skipped),
                  cash=final, annual=(final/CAPITAL)**(1/years)-1, dd=drawdown(nav)[3],
                  early=mid/CAPITAL-1, recent=final/mid-1, missing=daily.missing.sum(),
                  stranded=daily.stranded.sum(), orders=len(tables["orders"]), fills=len(trades),
                  late=trades.minute.gt(trades.start).sum(), cost=trades.fee.sum(),
                  amount=(trades.qty.abs()*trades.price).sum())
    verify(m, SimpleNamespace(**result), directory=dest)
    annual = []
    balance = CAPITAL
    for year, group in daily.groupby(daily.day.str[:4]):
        end = group.nav.iloc[-1]
        annual.append(dict(rule=rule, scenario=name, year=year, start=balance, nav=end, change=end/balance-1))
        balance = end
    print(rule, name, len(skipped), round(final, 2), round(result["dd"], 5), flush=True)
    return result, annual


def run():
    require(__debug__, "source audit required")
    OUT.mkdir(parents=True, exist_ok=True)
    members = sorted(pd.read_csv(HERE/"original105.csv", dtype=str).code)
    marks = {}
    checked = market_cache(members, OUT, marks)
    days = checked[1]
    require(len(members) == 105 and set(marks) == set(checked[0]) == set(members) | {"510300"}
            and len(days) == 1437 and days[0] == pd.Timestamp("2020-09-01")
            and days[-1] == pd.Timestamp("2026-08-06"), "coverage")
    m = assemble_pool("original", members, checked[0], days)
    dates = calendar()
    grid = times(dates).to_numpy().reshape(-1, 241)[(dates >= START) & (dates <= CUTOFF)]
    data = get(HERE, "V262_events")
    events = data[(data.period == "main") & (data.method == "minute_early") & data.actual.ne("cash")].set_index("day")
    require(len(events) == 47 and len(grid) == 1105, "population")
    original = get(ROOT/"v244", "risk")
    summary = []
    yearly = []
    for name in CASES:
        for rule in ("strict", "sell"):
            log = get(folder("original", rule, 2, 10), "minutes")
            result = account(rule, name, log, events, m, checked[0], marks, grid)
            ref = original[(original.pool == "original") & (original.rule == rule) & (original.age == 2)
                           & (original.rest == 10)]
            require(len(ref) == 1, "ambiguous baseline")
            base = ref.iloc[0]
            row = result[0]
            if name == "baseline":
                for k in ("cash", "annual", "dd", "early", "recent", "cost", "orders", "fills", "amount"):
                    require(abs(row[k]-base[k]) < 1e-6, "baseline mismatch " + k)
            row["delta_cash"] = row["cash"]-base.cash
            row["delta_dd"] = row["dd"]-base.dd
            summary.append(row)
            yearly.extend(result[1])
    pd.DataFrame(summary).to_csv(OUT/"summary.csv", index=False)
    pd.DataFrame(yearly).to_csv(OUT/"years.csv", index=False)


if __name__ == "__main__":
    run()
