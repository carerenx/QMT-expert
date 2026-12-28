# -*- coding: utf-8 -*-
# 只作历史模拟 python Stragety/Impulse/Impulse_v242_path.py。先运行V241，无实盘，见V242.md。
# 每年按旧段贡献或年成交额选两只配98股。2022年初5万元，结清后仅在名单变化年切换，本金不重置。
# 10点510300十日跌超4%高波动五股12日，三日涨超2.5%滞后动量五股3日。成交额中位至少一亿，
# 有量、3至90元、绝对涨跌低于9.3%。急跌先半仓确认后追加，单股新买限25%，1%分钟参与。
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from annual_path_core import NAMES, RESULTS, START, execute, expected_picks, schedule
from block_reset_core import CUTOFF
from main_data import times
from selection_core import calendar, market_cache
from supplement_core import RULES


def run(name):
    runs = schedule(name)
    codes = {c for plan in runs for c in plan["codes"]}
    dest = RESULTS / name
    dest.mkdir(parents=True, exist_ok=True)
    marks = {}
    cache, days = market_cache(codes, dest, marks)
    assert set(cache) == set(marks) == codes | {"510300"}
    grid = times(calendar()).to_numpy().reshape(-1, 241)
    dates = calendar()
    grid = grid[(dates >= START) & (dates <= CUTOFF)]
    ref = expected_picks(name, runs)
    print(name, len(codes), "audited", len(ref), "days", flush=True)
    results = []
    for rule in RULES:
        result = execute(name, rule, runs, cache, days, marks, grid, ref)
        results.append(result)
        print(name, rule, "closed", flush=True)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    RESULTS.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(max_workers=4) as workers:
        data = [item for result in workers.map(run, NAMES) for item in result]
    frame = pd.DataFrame([r[0] for r in data])
    assert len(frame) == 14 and not frame.duplicated(["name", "rule"]).any()
    frame.to_csv(RESULTS / "summary.csv", index=False)
    pd.DataFrame([s for _, items in data for s in items]).to_csv(RESULTS / "seams.csv", index=False)
    print(frame.round(5).to_string(index=False))
