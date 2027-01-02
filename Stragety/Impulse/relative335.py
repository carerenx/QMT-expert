# -*- coding: utf-8 -*-
# python Stragety/Impulse/relative335.py  见V335.md。只读原105的22次确认急涨，前五对当日其余合格股。
# 十点排名，10:11至第4日10:10，盘中和隔夜分拆。等金额价格诊断，不模拟委托。
from math import fsum
from statistics import mean, median

from market335 import FUND, OUT, september
from paired_pool307 import quote, rank, read
from reference331 import materials, save
from replay318 import Portfolio


def path(m, i, j, label):
    entry = m.bars[i, label, j]
    exit_bar = m.bars[i+3, 40, j]
    price = float(entry[3])
    shares = 1.
    dividends = 0.
    nights = []
    sessions = [float(m.close[i, j])-price]
    issues = []
    for t in range(i+1, i+4):
        opening = m.bars[t, 1, j]
        before = shares*m.close[t-1, j]
        cash = shares*m.div[t, j]
        shares *= m.split[t, j]
        dividends += cash
        nights.append(shares*opening[0]+cash-before)
        ending = m.close[t, j] if t < i+3 else exit_bar[3]
        sessions.append(shares*(ending-opening[0]))
        if not opening[4]:
            issues.append("open"+str(t-i))
    for tag, bar in (("buy", entry), ("sell", exit_bar)):
        if not bar[4]:
            issues.append(tag+"_zero")
        elif quote(bar, 1.)["outside"]:
            issues.append(tag+"_outside")
    gain = 100*((shares*exit_bar[3]+dividends)/price-1)
    intraday = 100*fsum(sessions)/price
    overnight = 100*fsum(nights)/price
    assert abs(gain-intraday-overnight) < 1e-8
    return dict(pct=round(float(gain), 9), inside=round(intraday, 9), overnight=round(overnight, 9),
                cash=round(float(dividends), 7), shares=round(float(shares), 7), issues=" ".join(issues))


def averages(rows, key):
    return round(mean(r[key] for r in rows), 8)


def daily(day, panel, hard):
    assert panel[0]["code"] == FUND and len(panel) > 10
    top = panel[1:6]
    other = panel[6:]
    group = dict(start=day, hard=int(day in hard), eligible=len(panel)-1,
                 names=" ".join(r["code"] for r in top), others=len(other),
                 others_down=sum(r["pct"] < 0 for r in other),
                 others_down_pct=round(100*sum(r["pct"] < 0 for r in other)/len(other), 5),
                 top_down=sum(r["pct"] < 0 for r in top), flagged=sum(bool(r["issues"]) for r in panel))
    for key in ("pct", "overnight", "inside", "later"):
        group["top_"+key] = averages(top, key)
        group["rest_"+key] = averages(other, key)
        group["fund_"+key] = panel[0][key]
        group["gap_"+key] = round(group["top_"+key]-group["rest_"+key], 8)
    assert abs(group["gap_pct"]-group["gap_overnight"]-group["gap_inside"]) < 1e-6
    return group


def summary(rows):
    groups = {"all": rows, "early": [r for r in rows if r["start"] < "20240101"],
              "late": [r for r in rows if r["start"] >= "20240101"],
              "hard": [r for r in rows if r["hard"]], "remaining": [r for r in rows if not r["hard"]]}
    results = []
    for name, group in groups.items():
        gaps = sorted(r["gap_pct"] for r in group)
        keys = ("top_pct", "rest_pct", "fund_pct", "gap_pct", "gap_overnight", "gap_inside",
                "top_later", "rest_later", "gap_later", "others_down_pct")
        out = dict(group=name, n=len(group), **{k: averages(group, k) for k in keys})
        out.update(gap_wins=sum(x > 0 for x in gaps), gap_median=round(median(gaps), 7),
                   gap_trim3=round(mean(gaps[:-3]), 7), both_down=sum(r["top_pct"] < 0 and r["rest_pct"] < 0 for r in group),
                   only_top_down=sum(r["top_pct"] < 0 <= r["rest_pct"] for r in group),
                   only_rest_down=sum(r["rest_pct"] < 0 <= r["top_pct"] for r in group),
                   top_below_fund=sum(r["top_pct"] < r["fund_pct"] for r in group))
        results.append(out)
    return results


def dates():
    events = [r for r in read("V307_paired.csv") if r["mode"] == "jump" and int(r["qualified"])]
    evidence = read("V334_old.csv")
    hard = {r["start"].replace("-", "") for r in evidence if float(r["best"]) < 0}
    assert len(events) == 22 and len(hard) == 5
    for day in hard:
        assert sum(r["start"].replace("-", "") == day and float(r["best"]) < 0 for r in evidence) == 4
    return events, hard


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, _ = materials(export=False)
    port = Portfolio(markets["net"])
    events, hard = dates()
    rows = []
    records = []
    for event in events:
        day = event["start"]
        i = port.days.index(day)
        mode, order = rank(port.m, i)
        assert mode == "jump" and len(order) == int(event["eligible"])
        panel = []
        original = []
        for ix, code in enumerate([FUND]+order):
            j = port.index[code]
            raw = path(markets["old"], i, j, 41)
            original.append(raw["pct"])
            p = path(port.m, i, j, 41)
            later = path(port.m, i, j, 45)
            panel.append(dict(start=day, code=code, rank=ix, **p, later=later["pct"], later_issues=later["issues"]))
        assert abs(original[0]-float(event["etf"])) < .00001
        assert abs(mean(original[1:6])-float(event["val_top"])) < .00001
        assert abs(mean(original[1:])-float(event["val_pool"])) < .00001
        rows.append(daily(day, panel, hard))
        records.extend(panel)
    save("panel", records, OUT)
    save("daily", rows, OUT)
    save("summary", summary(rows), OUT)
    fresh, issues = september()
    save("september", fresh, OUT)
    save("warnings", [dict(day=d, code=c, minute=t) for d, c, t in issues], OUT)
    print("verified", len(rows), "days", len(records)-len(rows), "eligible stock-days")


if __name__ == "__main__":
    run()
