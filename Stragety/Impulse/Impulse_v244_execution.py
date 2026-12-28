# -*- coding: utf-8 -*-
# 仅历史回放 python Stragety/Impulse/Impulse_v244_execution.py。须先运行V242，见V244.md，无实盘。
# 2022年初5万元，原池与补七取价提前2/3根、余单0/10根、两种一价退出。510300十点十日跌超4%
# 高波动五股12日，三日涨超2.5%滞后动量五股3日。20日成交额中位至少1亿，3至90元，有量，
# 绝对涨跌低于9.3%。急跌半仓确认追加，单股新买限25%，1%分钟参与，纯退出至60分钟。
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from annual_path_core import RESULTS, START
from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from paired_replay_core import simulate
from selection_core import assemble_pool, calendar, market_cache

OUT = ROOT / "v244"


def run(job):
    name, rule = job
    root = OUT / name / rule
    root.mkdir(parents=True, exist_ok=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str)[name].dropna().tolist()
    marks = {}
    cache, days = market_cache(members, root, marks)
    assert len(days) == 1437 and len(members) == 105 and set(marks) == set(cache) == set(members) | {"510300"}
    m = assemble_pool(name, members, cache, days)
    dates = calendar()
    grid = times(dates).to_numpy().reshape(-1, 241)[(dates >= START) & (dates <= CUTOFF)]
    ref = RESULTS / name / rule
    log = pd.read_csv(ref / "minutes.csv", keep_default_na=False)
    fields = ["day", "mode", "left", "picks", "positive", "decide", "exposure"]
    assert len(log) == len(grid) == 1105
    rows = []
    for age, rest in product((2, 3), (10, 0)):
        folder = root / f"age{age}_rest{rest}"
        folder.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=folder) as tmp:
            data = simulate(Path(tmp) / "paper.db", m, rule, START, capital=CAPITAL, through=CUTOFF,
                            quote_age=age, rest_minutes=rest)
        for key, table in data.items():
            filename = key+".csv"
            table.to_csv(folder / filename, index=False)
            if age == 2 and rest == 10:
                assert (folder/filename).read_bytes() == (ref/filename).read_bytes(), (name, rule, key)
        ticks = data["minutes"]
        pd.testing.assert_frame_equal(ticks[fields], log[fields], check_dtype=False, check_exact=True)
        daily = data["daily"].set_index("day")
        assert settled(daily.iloc[-1]) and daily.index[-1] == CUTOFF and daily.index[0] == START
        goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in ticks.picks], index=ticks.day)
        assets, checks = account_window(name, cache, marks, days, grid, folder, goals, CAPITAL)
        nav = np.r_[CAPITAL, assets["nav"]]
        np.testing.assert_allclose(nav[241::241], daily.nav, atol=1e-6, rtol=0)
        np.testing.assert_allclose(checks.close, daily.nav, atol=1e-6, rtol=0)
        trades = data["fills"]
        assert (trades.minute-trades.start).between(0, rest).all()
        final = daily.cash.iloc[-1]
        years = (pd.Timestamp(CUTOFF)-pd.Timestamp("2021-12-31")).days/365.25
        mid = daily.loc[:"2023-12-31"].nav.iloc[-1]
        rows.append(dict(pool=name, rule=rule, age=age, rest=rest, cash=final, annual=(final/CAPITAL)**(1/years)-1,
                         dd=drawdown(nav)[3], early=mid/CAPITAL-1, recent=final/mid-1,
                         missing=daily.missing.sum(), stranded=daily.stranded.sum(), orders=len(data["orders"]),
                         fills=len(trades), late=trades.minute.gt(trades.start).sum(), cost=trades.fee.sum(),
                         amount=(trades.price*trades.qty.abs()).sum(), peak=(assets["largest"]/assets["nav"]).max()))
        print(name, rule, age, rest, "matched decisions and settled", flush=True)
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=4) as workers:
        jobs = product(("original", "turn7"), ("strict", "sell"))
        data = pd.DataFrame([row for group in workers.map(run, jobs) for row in group])
    assert len(data) == 16 and not data.duplicated(["pool", "rule", "age", "rest"]).any()
    data.to_csv(OUT / "risk.csv", index=False)
    print(data.round(4).to_string(index=False))
