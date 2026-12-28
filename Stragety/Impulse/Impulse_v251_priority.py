# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/Impulse_v251_priority.py。须先完成V250，见V251.md。无下单入口。
# 原105和补七各取20日全日成交额、同刻量乘昨收、今早09:55至09:59量乘昨收三种升序。
# 全池前35只及分配后每批一只，检验首批1%分钟量不足与全天未达首批预算股数。不改目标或买卖。
import pandas as pd

from capacity_priority_core import GROUPS, METHODS, align, ranks, summarize
from capital_core import BASE
from execution_review_core import get
from main_data import ROOT
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v251"


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    assert len(codes) == 144
    cache, days = market_cache(codes, OUT)
    panels = []
    for name in ("original", "turn7"):
        m = assemble_pool(name, members[name].dropna().tolist(), cache, days)
        panels.append(ranks(m))
    scores = pd.concat(panels, ignore_index=True)
    assert len(scores) == 232050
    scores.to_csv(OUT/"ranks.csv", index=False)
    # Only now read actual targets and budgets.
    result = align(scores, get(ROOT/"v250", "budget"))
    assert len(result) == 4358 and result.short.sum() == 46 and result.limited.sum() == 208
    result.to_csv(OUT/"targets.csv", index=False)
    core = summarize(result, ["pool", "period"])
    total = summarize(result, ["pool"])
    core.to_csv(OUT/"periods.csv", index=False)
    total.to_csv(OUT/"pools.csv", index=False)
    summarize(result, ["pool", "rest", "time"]).to_csv(OUT/"execution.csv", index=False)
    cols = GROUPS+["code", "time", "possible", "first", "bought", "limited", *METHODS]
    cols += ["one_"+k for k in METHODS]+["list_"+k for k in METHODS]
    result.loc[result.short, cols].to_csv(OUT/"short.csv", index=False)
    print(core.query("label=='short' and scope=='one'").to_string(index=False))
    print(total[["pool","label","scope","method","checks","positives","hit","distinct","any_match","all_match"]].to_string(index=False))
