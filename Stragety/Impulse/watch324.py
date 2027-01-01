# -*- coding: utf-8 -*-
# python Stragety/Impulse/watch324.py  仅生成2026-12-31收盘的离线核查顺序，详见V324.md。
# 全105保留。前夜有量、3至90元内、20日成交额中位至少1亿者优先，昨日大幅变动仅标记。
# 急跌按20日对数波动，急涨按早十日连乘。十点仍须依原规则重查全池，无交易入口。
from math import log
from math import prod
from statistics import median
from statistics import stdev

from daily321 import END
from daily321 import ROOT
from daily321 import save
from daily321 import source_inputs
from daily321 import verify


def prep(book, codes, dates, blocked):
    assert len(dates) == 20 and dates == sorted(set(dates)) and dates[-1] == END
    assert not set(codes) & blocked
    records = []
    for code in codes:
        bars = [book[code][d] for d in dates]
        ratios = [r["close"]/r["ref"] for r in bars]
        last = bars[-1]
        cash = median(r["amount"] for r in bars)
        records.append(dict(asof=END, code=code, prior=last["close"], change_pct=(ratios[-1]-1)*100,
                            large_move=int(abs(ratios[-1]-1) >= .093), median_amount=cash,
                            priority=int(3 < last["close"] < 90 and last["volume"] > 0 and cash >= 1e8),
                            dip=stdev(log(t) for t in ratios), jump=prod(ratios[:10])))
    for mode in ("dip", "jump"):
        order = sorted(records, key=lambda r: (-r["priority"], -r[mode], r["code"]))
        for rank, record in enumerate(order, 1):
            record[mode+"_rank"] = rank
    for r in records:
        r["review5"] = int(r["priority"] and min(r["dip_rank"], r["jump_rank"]) <= 5)
        r["review10"] = int(r["priority"] and min(r["dip_rank"], r["jump_rank"]) <= 10)
    return sorted(records, key=lambda r: (min(r["dip_rank"], r["jump_rank"]), r["code"]))


if __name__ == "__main__":
    x = source_inputs()
    verify(x)
    rows = prep(x["book"], x["members"]["original"], x["calendar"][-20:], x["blocked"])
    assert len({r["code"] for r in rows}) == len(rows) == 105
    save("watch", [{k: round(v, 10) if isinstance(v, float) else v for k, v in r.items()}
                   for r in rows], ROOT/"v324")
    for key in ["dip_rank", "jump_rank"]:
        print(key, [r["code"] for r in sorted(rows, key=lambda r: r[key])[:10]])
    print([r["code"] for r in rows if r["large_move"]], sum(r["priority"] for r in rows))
