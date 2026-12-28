# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/Impulse_v243_ceiling.py。须有V242账本。无实盘入口，见V243.md。
# 从2026-01-06结清余额重放原105。十点510300十日跌超4%取高波动五股12日，否则三日涨超2.5%取滞后动量五股3日。
# 急跌半仓确认后追加，新买单股限25%。只收紧1月12至14日002044的模拟卖出成交，按日限0至2800股，
# 保留1%分钟参与、限价和10根余单，15日起解除，不更改行情、信号、申报数量或原有费用。
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from exit_cap_core import GROUPS, OUT, QUOTAS, load, run_case


def run(group):
    inputs = load(group)
    rows = []
    for cap in QUOTAS:
        if group == "d12" and cap in (0, 2800):
            continue
        rows.append(run_case(inputs, group, cap))
        if cap % 500 == 0:
            print(group, cap, "complete", flush=True)
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    baseline = load("d12")
    rows = [run_case(baseline, "d12", cap) for cap in (0, 2800)]
    print("Both V242 endpoints replicated", flush=True)
    del baseline
    with ProcessPoolExecutor(max_workers=4) as workers:
        rows.extend(r for group in workers.map(run, GROUPS) for r in group)
    frame = pd.DataFrame(rows).sort_values(["group", "quota"])
    assert len(frame) == 116 and not frame.duplicated(["group", "quota"]).any()
    frame.to_csv(OUT / "cases.csv", index=False)
    print(frame.groupby("group").cash.agg(["min", "max"]))
