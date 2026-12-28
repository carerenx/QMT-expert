# -*- coding: utf-8 -*-
# 只读历史回测 python Stragety/Impulse/Impulse_v245_recent.py。须已完成V244。无实盘，见V245.md。
# 2024至2026年初分别空仓5万，使用此前最多40个交易日还原等待期，不接旧仓。10点510300十日跌超4%
# 高波动五股12日，否则三日涨超2.5%滞后动量五股3日。20日成交额中位至少1亿，3至90元，有量，
# 绝对涨跌低于9.3%。急跌先半仓确认追加，新买限25%，参与1%。两种取价、余单和一价撮合。
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from execution_review_core import folder, get
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from paired_replay_core import simulate
from selection_core import assemble_pool, calendar, market_cache

OUT = ROOT / "v245"


def run(job):
    pool, rule = job
    dest = OUT / pool / rule
    dest.mkdir(parents=True, exist_ok=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str)[pool].dropna().tolist()
    marks = {}
    cache, days = market_cache(members, dest, marks)
    assert set(marks) == set(cache) == set(members) | {"510300"} and len(days) == 1437
    m = assemble_pool(pool, members, cache, days)
    dates = calendar()
    grid = times(dates).to_numpy().reshape(-1, 241)
    rows = []
    fields = ["day", "mode", "left", "picks", "positive", "decide", "exposure"]
    for year, age, rest in product((2024, 2025, 2026), (2, 3), (10, 0)):
        block = (dates.year >= year) & (dates <= CUTOFF)
        first = str(dates[block][0].date())
        previous = str(dates[dates.get_loc(first)-1].date())
        root = dest / f"age{age}_rest{rest}" / str(year)
        root.mkdir(exist_ok=True, parents=True)
        src = folder(pool, rule, age, rest)
        ref = get(src, "minutes").set_index("day")
        expected = ref.loc[first:CUTOFF].reset_index()
        initial = ref.at[previous, "left"]
        with TemporaryDirectory(dir=root) as tmp:
            data = simulate(Path(tmp)/"paper.db", m, rule, first, through=CUTOFF, recover=True,
                            quote_age=age, rest_minutes=rest)
        for k, f in data.items():
            f.to_csv(root / (k+".csv"), index=False)
        daily = data["daily"].set_index("day")
        ticks = data["minutes"]
        assert ticks.initial.eq(initial).all() and initial == (2 if year == 2024 else 0)
        assert ticks.iloc[:initial].picks.eq("").all() and daily.iloc[:initial].cash.eq(CAPITAL).all()
        pd.testing.assert_frame_equal(ticks[fields].iloc[initial:], expected[fields].iloc[initial:],
                                      check_dtype=False, check_exact=True)
        assert settled(daily.iloc[-1]) and daily.index[-1] == CUTOFF and len(daily) == block.sum()
        goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in ticks.picks], index=ticks.day)
        assets, checks = account_window(pool, cache, marks, days, grid[block], root, goals, CAPITAL)
        nav = np.r_[CAPITAL, assets["nav"]]
        np.testing.assert_allclose(nav[241::241], daily.nav, atol=1e-6, rtol=0)
        np.testing.assert_allclose(checks.close, daily.nav, atol=1e-6, rtol=0)
        trades = data["fills"]
        fresh = ticks[((ticks["mode"] == "dip") & (ticks.left == 11)) |
                      ((ticks["mode"] == "jump") & (ticks.left == 2))]
        old = get(src, "daily").set_index("day")
        prior = old.at[CUTOFF, "nav"]/old.at[previous, "nav"]-1
        cash = daily.cash.iloc[-1]
        years = (pd.Timestamp(CUTOFF)-pd.Timestamp(previous)).days/365.25
        rows.append(dict(pool=pool, rule=rule, age=age, rest=rest, year=year, first=first, wait=initial,
                         first_event=fresh.day.iloc[0], events=len(fresh), days=len(daily), cash=cash,
                         gain=cash/CAPITAL-1, annual=(cash/CAPITAL)**(1/years)-1, prior=prior,
                         dd=drawdown(nav)[3], peak=(assets["largest"]/assets["nav"]).max(),
                         orders=len(data["orders"]), fills=len(trades), cost=trades.fee.sum(),
                         amount=(trades.qty.abs()*trades.price).sum(), late=trades.minute.gt(trades.start).sum(),
                         missing=daily.missing.sum(), stranded=daily.stranded.sum(), blocked=daily.blocked.sum()))
        print(pool, rule, year, age, rest, "aligned", flush=True)
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=4) as workers:
        jobs = product(("original", "turn7"), ("strict", "sell"))
        risk = pd.DataFrame([row for batch in workers.map(run, jobs) for row in batch])
    assert len(risk) == 48 and not risk.duplicated(["pool", "rule", "age", "rest", "year"]).any()
    risk.to_csv(OUT / "risk.csv", index=False)
    print(risk.groupby(["pool", "year"]).cash.agg(["min", "max"]))
