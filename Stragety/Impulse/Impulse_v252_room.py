# -*- coding: utf-8 -*-
# 只读诊断 python Stragety/Impulse/Impulse_v252_room.py。先完成V251，详见V252.md。无实盘入口。
# V244原池与补七16条路径。首批预算含费整手数固定，求再涨到哪一分会少一手。
# 每批最多查两只，对比前夜同刻量最小两只、少一手所需涨幅最小两只及各取一只。保留原委托和撮合。
from collections import defaultdict

import pandas as pd

from capital_core import BASE
from execution_review_core import folder, get, limit_at
from main_data import ROOT
from price_room_core import BATCH, boundary, rank_targets, summary
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v252"


def snapshots(m, targets):
    result = []
    for row in targets.itertuples():
        i = m.days.get_loc(row.day)
        j = m.codes.index(row.code)
        ref = m.reference[i, j]
        bar = m.bars[i, int(row.time)-row.age, j]
        assert bar[4] == row.volume and row.limit == limit_at(1, bar[3], ref)
        metrics = boundary(row.budget, row.limit, ref, row.possible)
        result.append(dict(reference=ref, **metrics))
    return pd.concat([targets.reset_index(drop=True), pd.DataFrame(result)], axis=1)


def attach_outcomes(ranked):
    checks = []
    for key, cases in ranked.groupby(BATCH[:-1]):
        buys = defaultdict(list)
        for order in get(folder(*key), "orders").itertuples():
            if order.side == 1:
                buys[order.date,order.code].append(order)
        for r in cases.itertuples():
            records = buys.pop((r.day,r.code))
            assert len(records) == r.orders and sum(o.qty for o in records) == r.bought
            first = records[0]
            # A positive price and budget need not allow even one lot at the first snapshot.
            if r.first:
                assert first.minute == r.time and first.limit == r.limit and first.submit == r.first
            else:
                assert first.minute > r.time and 0 < r.volume < 10000
            next_price = records[1].limit if len(records)>1 else 0.
            crossed = first.qty == 0 and round(next_price*100) >= r.first_cent
            checks.append(dict(index=r.Index, first_order_minute=first.minute, first_order_limit=first.limit,
                               first_fill=first.qty, next_limit=next_price,
                               crossed=crossed, repriced=crossed and r.short))
        assert not buys
    return ranked.join(pd.DataFrame(checks).set_index("index"), validate="one_to_one")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    cache, days = market_cache(codes, OUT)
    market = assemble_pool("union", codes, cache, days)
    source = get(ROOT/"v251", "targets")
    assert len(source) == 4358
    visible = BATCH+["code", "clock", "time", "limit", "budget", "possible", "volume"]
    ranks = rank_targets(snapshots(market, source[visible]))
    targets = ranks.merge(source, on=visible, validate="one_to_one")
    data = attach_outcomes(targets)
    assert len(data) == len(source) and data.short.sum() == 46
    data.to_csv(OUT/"targets.csv", index=False)
    results = summary(data)
    results.to_csv(OUT/"results.csv", index=False)
    cols = BATCH+["code", "budget", "limit", "possible", "first", "first_order_minute", "first_order_limit", "first_fill", "next_limit",
                  "bought", "first_cent", "cap_cent", "reachable", "change", "clock", "two_clock",
                  "two_price", "mixed", "short", "crossed", "repriced"]
    data.loc[data.short | data.crossed, cols].to_csv(OUT/"cases.csv", index=False)
    print(results.query("label=='short' and not exclude").to_string(index=False))
    print("not reachable", (~data.reachable).sum(), "crossed", data.crossed.sum(), "short", data.repriced.sum())
