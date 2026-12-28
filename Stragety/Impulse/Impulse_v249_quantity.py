# -*- coding: utf-8 -*-
# 离线核查 python Stragety/Impulse/Impulse_v249_quantity.py。先运行check_lot248.py，详见V249.md，无交易入口。
# 核对V244原105与补七、V248成交限制。十点510300十日跌超4%取高波动五股12日，三日涨超2.5%取滞后动量五股3日。
# 只读既有账。买量按同日同股各次已买加本笔申报取最大值，减最终已买。重报不重复累加。
import pandas as pd

from capital_core import BASE
from execution_review_core import folder, get, verify
from main_data import ROOT
from quantity_review_core import review_path
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v249"
KEYS = ["pool", "rule", "age", "rest"]


def history(m):
    cases = get(ROOT/"v244", "risk")
    assert len(cases) == 16 and not cases.duplicated(KEYS).any()
    rows = []
    for r in cases.itertuples():
        path = folder(r.pool, r.rule, r.age, r.rest)
        daily, trades, orders = verify(m, r)
        log = get(path, "minutes").set_index("day")
        panel = review_path(m, log, daily, orders, trades, r.rest)
        meta = {k: getattr(r, k) for k in KEYS}
        assert sum(p["missed"] for p in panel) == r.missing
        rows.extend(dict(**meta, **p) for p in panel)
    result = pd.DataFrame(rows)
    assert not result.duplicated(KEYS+["day", "code"]).any()
    return result


def controls(m):
    src = ROOT/"v248"
    pairs = get(src, "pairs").query("mode=='day'")
    assert len(pairs) == 24 and not pairs.duplicated(["rule", "age", "rest", "provider"]).any()
    rows = []
    for r in pairs.itertuples():
        day = "2026-06-10" if r.rest == 0 else "2026-06-09"
        record = dict(rule=r.rule, age=r.age, rest=r.rest, provider=r.provider, day=day)
        for name in ("control", "day"):
            path = src/"turn7"/r.rule/f"age{r.age}_rest{r.rest}"/r.provider/name
            daily = get(path, "daily").set_index("day")
            log = get(path, "minutes").set_index("day")
            panel = review_path(m, log, daily, get(path, "orders"), get(path, "fills"), r.rest)
            focus = [p for p in panel if p["code"] == "600176" and p["day"] == day]
            assert len(focus) == 1
            for k in ("bought", "initial", "peak", "unfilled_sum", "gap", "held", "attempts"):
                record[name+"_"+k] = focus[0][k]
        record["change"] = record["day_gap"]-record["control_gap"]
        record["expected"] = -r.share_change
        record["passed"] = record["change"] == record["expected"]
        rows.append(record)
    return pd.DataFrame(rows)


def stats(frame, keys):
    panel = frame.assign(ordered=frame.orders.gt(0), repeat=frame.orders.gt(1),
                         zero=frame.gap.gt(0)&frame.held.eq(0), no_order=frame.held.eq(0)&frame.orders.eq(0),
                         held_new=frame.hidden.eq(1)&frame.opening.eq(0),
                         held_add=frame.hidden.eq(1)&frame.opening.gt(0),
                         false_alarm=frame.gap.eq(0)&frame.unfilled_sum.gt(0))
    fields = ["ordered", "repeat", "orders", "missed", "zero", "no_order", "held_new", "held_add",
              "hidden", "false_alarm", "unfilled_sum", "gap", "excess"]
    result = panel.groupby(keys)[fields].sum().reset_index()
    assert (result.missed == result.zero+result.no_order).all()
    assert (result.hidden == result.held_new+result.held_add).all()
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    assert len(codes) == 144
    cache, days = market_cache(codes, OUT)
    market = assemble_pool("union", codes, cache, days)
    positive = controls(market)
    positive.to_csv(OUT/"controls.csv", index=False)
    print("matched", positive.passed.sum(), "of", len(positive), flush=True)
    history_rows = history(market)
    history_rows.to_csv(OUT/"targets.csv", index=False)
    overview = stats(history_rows, KEYS)
    yearly = stats(history_rows.assign(year=history_rows.day.str[:4]), KEYS+["year"])
    issues = history_rows.loc[(history_rows.gap > 0) | (history_rows.missed > 0)]
    overview.to_csv(OUT/"overview.csv", index=False)
    yearly.to_csv(OUT/"years.csv", index=False)
    issues.to_csv(OUT/"issues.csv", index=False)
    print(overview.to_string(index=False))
    print("targets", len(history_rows), "issues", len(issues))
