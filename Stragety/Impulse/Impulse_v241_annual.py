# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/Impulse_v241_annual.py。须先运行V239和V240的回放、核验。无实盘，见V241.md。
# 2022至2026年初只用已结清段的累计边际贡献选两只，配合固定98只，段内跨年不换。
# 沿用V240的5万元独立分钟账，十点510300十日跌超4%选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 急跌半仓确认后追加，单股新买限25%，1%分钟参与。与年度成交额、2020年额和年度全部两只组合比较。
from pathlib import Path

import pandas as pd

from annual_additions_core import OUTPUT, YEARS, assess, boundaries, choose, freeze, payoffs
from selection_core import calendar, market_cache
from subset_effect_core import DEST
from supplement_core import RULES


def prepare():
    priority = pd.read_csv(Path(__file__).with_name("V210_pools.csv"), dtype=str).turn7.tolist()[98:]
    assert len(priority) == len(set(priority)) == 7
    cache, days = market_cache(priority, OUTPUT)
    days_expected = calendar()
    turnover = pd.DataFrame({c: cache[c]["amount"] for c in priority}, index=days)
    dates = boundaries()
    block = pd.read_csv(DEST / "by_block.csv", dtype={"code": str}, float_precision="round_trip")
    history = block[block.rule == "strict"].pivot(index="first", columns="code", values="net")
    assert history.index.equals(dates.index)
    rows = []
    for year in YEARS:
        mask = turnover.index.year == year-1
        assert turnover.index[mask].equals(days_expected[days_expected.year == year-1])
        rows.extend(choose(year, dates, history, turnover.loc[mask], priority))
    frame = pd.DataFrame(rows)
    frame.to_csv(OUTPUT / "scores.csv", index=False)
    return dates, sorted(priority), freeze(frame, sorted(priority))


def main():
    OUTPUT.mkdir(exist_ok=True, parents=True)
    dates, codes, selection = prepare()
    plan = pd.read_csv(DEST / "plan.csv")
    raw = pd.read_csv(DEST / "cases.csv", float_precision="round_trip")
    report = []
    for rule in RULES:
        delta = payoffs(rule, plan, raw, dates)
        report.append(assess(rule, delta, dates, selection, codes))
        delta.to_csv(OUTPUT / (rule + ".csv"))
    for index, name in enumerate(("years", "summary")):
        frame = pd.concat([r[index] for r in report], ignore_index=True)
        frame.to_csv(OUTPUT / (name + ".csv"), index=False)
        part = frame if name == "summary" else frame[(frame.rule == "strict") & (frame.method != "turn7")]
        print(part.round(4).to_string(index=False))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
