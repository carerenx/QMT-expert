# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/Impulse_v250_budget.py。先完成V249，详见V250.md，无实盘入口。
# 原池与补七十点510300十日跌超4%高波动五股12日，三日涨超2.5%滞后动量五股3日。急跌半仓确认追加。
# 用首批时点前2或3根报价、25%新买上限和1%参与率核对全部买单，比较预算整手、日内申报和成交。
import pandas as pd

from capital_core import BASE
from execution_review_core import folder, get
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from snapshot_quantity_core import audit

OUT = ROOT/"v250"
KEYS = ["pool", "rule", "age", "rest"]


def classify(data):
    positive = data.volume.gt(0)
    held = data.held.gt(0)
    short = data.bought.lt(data.possible)
    gap = data.gap.gt(0)
    return data.assign(no_volume=~positive, below_lot=positive & data.possible.eq(0),
                       limited=positive & data.capacity.lt(data.possible),
                       short=positive & short, visible=positive & short & ~held,
                       hidden=positive & short & held, both=positive & short & held & gap,
                       budget_only=positive & short & held & ~gap, order_only=positive & ~short & held & gap,
                       extra=positive & data.bought.gt(data.possible))


def summarize(data, by):
    count = ["no_volume", "below_lot", "limited", "short", "visible", "hidden", "both",
             "budget_only", "order_only", "extra", "slots"]
    rows = data.assign(slots=1).groupby(by)[count].sum().reset_index()
    assert rows.hidden.eq(rows.both+rows.budget_only).all()
    assert rows.short.eq(rows.hidden+rows.visible).all()
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    cache, days = market_cache(codes, OUT)
    result = []
    for pool, cases in get(ROOT/"v244", "risk").groupby("pool"):
        m = assemble_pool(pool, members[pool].dropna().tolist(), cache, days)
        for r in cases.itertuples():
            meta = {k: getattr(r, k) for k in KEYS}
            detail = audit(m, r, folder(pool, r.rule, r.age, r.rest))
            result.extend(dict(**meta, **entry) for entry in detail)
        print(pool, len(cases), "paths matched", flush=True)
    targets = get(ROOT/"v249", "targets")
    keys = KEYS+["day", "code"]
    joined = targets.merge(pd.DataFrame(result), how="outer", on=keys, validate="one_to_one", indicator=True)
    assert len(joined) == len(targets) == 24960 and not joined._merge.eq("right_only").any()
    omitted = joined.loc[joined._merge == "left_only"]
    assert omitted.orders.eq(0).all() and omitted.bought.eq(0).all()
    unplanned = omitted.loc[omitted.held == 0, targets.columns]
    unplanned.to_csv(OUT/"unplanned.csv", index=False)
    data = classify(joined.loc[joined._merge == "both"].drop(columns="_merge"))
    data.to_csv(OUT/"budget.csv", index=False)
    gaps = data.loc[data.short | data.gap.gt(0) | data.no_volume]
    gaps.to_csv(OUT/"issues.csv", index=False)
    rows = summarize(data, KEYS)
    assert len(rows) == 16 and data.orders.sum() == 4876
    rows.to_csv(OUT/"overview.csv", index=False)
    years = summarize(data.assign(year=data.day.str[:4]), KEYS+["year"])
    years.to_csv(OUT/"years.csv", index=False)
    print(rows.to_string(index=False))
    print("unplanned & absent", len(unplanned), "review items", len(gaps))
