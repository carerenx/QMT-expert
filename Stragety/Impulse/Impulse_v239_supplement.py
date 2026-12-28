# -*- coding: utf-8 -*-
# 离线回放 python Stragety/Impulse/Impulse_v239_supplement.py，前置V193、V234，无实盘，见V239.md。
# 2020年指数内合成前98固定，指数外按年成交额前七分组。10点510300十日跌超4%取高波动五股12日，
# 否则三日涨超2.5%取滞后动量五股3日。前20日成交额中位至少1亿，3至90元，有量，绝对涨跌低于9.3%。
# 急跌先半预算，三日确认后追加。新买限25%，1%分钟参与，空目标退出60分钟，压力费用、两种一价退出。
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

import pandas as pd

from main_data import times
from selection_core import assemble_pool, calendar, market_cache
from supplement_core import MAIN, OUT, candidates, run_pool


def batch(job):
    groups, names = job
    dest = OUT / "checks" / names[0]
    dest.mkdir(parents=True, exist_ok=True)
    marks = {}
    cache, days = market_cache(groups["turn7"], dest, marks)
    assert len(days) == 1437 and set(marks) == set(cache) == set(groups["turn7"]) | {"510300"}
    grid = times(calendar())[-1355*241:].to_numpy().reshape(-1, 241)
    print(names[0], "minute audit complete", flush=True)
    rows = []
    for name in names:
        market = assemble_pool(name, groups[name], cache, days)
        inputs = SimpleNamespace(market=market, cache=cache, marks=marks, grid=grid)
        rows.append(run_pool(inputs))
        del inputs
        del market
    return pd.concat(rows, ignore_index=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    groups = candidates()
    OUT.mkdir(exist_ok=True, parents=True)
    pd.DataFrame({name: pd.Series(codes) for name, codes in groups.items()}).to_csv(OUT / "members.csv", index=False)
    remaining = sorted(set(groups) - set(MAIN))
    jobs = [(groups, [name] + remaining[i::len(MAIN)]) for i, name in enumerate(MAIN)]
    with ProcessPoolExecutor(max_workers=4) as workers:
        table = pd.concat(workers.map(batch, jobs), ignore_index=True)
    assert len(table) == 2504 and table.flat.all()
    assert not table.duplicated(["pool", "rule", "label"]).any()
    table.to_csv(OUT / "summary.csv", index=False)
    print("Verified", len(table), "settled accounts", flush=True)
