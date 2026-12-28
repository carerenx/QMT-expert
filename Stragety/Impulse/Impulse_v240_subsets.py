# -*- coding: utf-8 -*-
# 离线回放 python Stragety/Impulse/Impulse_v240_subsets.py。先运行V239，无实盘，见V240.md。
# 98股加七只的所有子集，逐段空仓5万。510300十点十日跌超4%取高波动五股12日，否则三日涨超2.5%
# 取滞后动量五股3日。前20日成交额中位至少1亿、3至90元、有量、绝对涨跌低于9.3%，急跌半仓确认追加。
# 25%新买上限和1%分钟参与。两种一价退出按同段同顺序目标分别回放，未结清即停。
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

import pandas as pd

from block_reset_core import base_for
from main_data import times
from selection_core import assemble_pool, calendar, market_cache
from subset_effect_core import DEST, choices, layout
from supplement_core import RULES, replay
from supplement_report_core import account_check


def run(job):
    groups, tasks, orders, label = job
    audit = DEST / "checks" / label
    audit.mkdir(exist_ok=True, parents=True)
    marks = {}
    cache, days = market_cache(groups[127], audit, marks)
    assert len(days) == 1437 and set(cache) == set(marks) == groups[127] | {"510300"}
    grid = times(calendar())[-1355*241:].to_numpy().reshape(-1, 241)
    refs = {rule: base_for("turn7", rule) for rule in RULES}
    rows = []
    for rep, items in tasks.groupby("rep"):
        pool = f"set{rep:03d}"
        m = assemble_pool(pool, sorted(groups[rep]), cache, days)
        inputs = SimpleNamespace(market=m, cache=cache, marks=marks, grid=grid)
        for rule, (frames, blocks) in refs.items():
            chosen = blocks[blocks["first"].isin(items["first"])]
            assert len(chosen) == len(items)
            for block in chosen.itertuples():
                row = replay(inputs, rule, block, frames["minutes"], output=DEST)
                hits, _ = account_check(SimpleNamespace(**row), groups[rep], orders, output=DEST)
                expected = items.loc[items["first"] == block.first, "picks"].item()
                assert list(hits) == block.names.split() and "|".join(hits.values()) == expected
                rows.append(dict(rep=rep, **row))
        print(label, pool, len(items), "matched in both rules", flush=True)
        del inputs
        del m
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    groups, outside = choices()
    plan, orders = layout(groups)
    DEST.mkdir(exist_ok=True, parents=True)
    plan.to_csv(DEST / "plan.csv", index=False)
    selected = plan[plan.rep == plan["mask"]]
    assert len(selected) == len(plan.drop_duplicates(["first", "picks"]))
    tasks = [(groups, selected[selected.rep == 0], orders, "base"),
             (groups, selected[selected.rep != 0], orders, "other")]
    with ProcessPoolExecutor(max_workers=2) as workers:
        result = pd.DataFrame([row for chunk in workers.map(run, tasks) for row in chunk])
    assert len(result) == len(selected)*2 and result.flat.all()
    assert not result.duplicated(["first", "rep", "rule"]).any()
    result.to_csv(DEST / "cases.csv", index=False)
    print(len(result), "newly verified accounts", flush=True)
