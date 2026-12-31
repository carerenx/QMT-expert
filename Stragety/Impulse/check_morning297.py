# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_morning297.py。V297.md。只读12月31日V279前四批与V278、V295盘前档。
# 复核09:33与十点、两列前五及10:09重复观察。仅条件测算，无下载、账户、委托或回填。
import csv
from datetime import datetime
from decimal import Decimal
from fractions import Fraction

import capture279 as capture
from check_watch295 import evaluate as page
from main_data import ROOT
from price_interval293 import evaluate, fund_result, grid, ranking
from review_prices293 import extract

OUT = ROOT/"v297"
SIDES = ("dip", "jump")
ETF = "510300"


def save(name, rows):
    OUT.mkdir(exist_ok=True)
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def load():
    config = capture.inputs()
    answer = capture.replay(*config, until="close")
    report = answer[1]
    if report["status"] != dict(early="ok", morning="ok", first="ok", second="ok"):
        raise ValueError("四批未全部通过，不能按完整上午复算")
    assert report["hold_state"] == "unknown" and report["orders_allowed"] is False and not report["errors"]
    return config[0], config[1], answer[0], report["results"]


def events(report):
    rows = []
    for stage, count in zip(("early", "morning", "first", "second"), (106, 212, 20, 20), strict=True):
        r = capture.read(capture.OUT/stage/"finish.json")
        assert r["source"]["count"] == count and r["status"] == "ok"
        assert capture.digest(capture.encode(report[stage])) == r["result"]
        elapsed = datetime.fromisoformat(r["finished"])-datetime.fromisoformat(r["started"])
        rows.append(dict(stage=stage, count=count, start=r["started"], finish=r["finished"],
                         seconds=elapsed.total_seconds(), source=r["source"]["seal"], result=r["result"]))
    return rows


def check_previous(folder, early):
    changed = []
    for c, x in early.items():
        raw = capture.read(folder/(c+"_minute.json"))
        value = capture.snap(capture.select(raw, c, capture.DAY), capture.DAY, 3)
        assert x["label"] == value["label"] == "0933"
        assert set(x) == set(value)
        for key in x:
            if x[key] != value[key]:
                changed.append(c+"/"+key)
    return " ".join(changed)


def measure(plan, refs, key, quotes, prior, early, expected, changed, html):
    status = evaluate({c: dict(price=q["close"], ref=refs[c], volume=q["volume"], low=q["close"], high=q["close"])
                       for c, q in quotes.items() if c != ETF})
    valid = {c for c, flag in status["fixed"].items() if flag}
    price = quotes[ETF]["close"]
    cut = tuple(Fraction(plan[s+"_ratio"])*Fraction(refs[ETF]) for s in SIDES)
    mode = fund_result(price, price, price, cut)
    assert quotes[ETF]["volume"] > 0 and set(refs) == set(quotes)
    values = {c: [grid(q["close"], 100)]*2+[q["volume"] > 0] for c, q in quotes.items() if c != ETF}
    browser = page(dict(trials=[], archive=[dict(p=html, values=values, a=mode["fund_tick"], b=mode["fund_tick"])],
                        fund=[]))["archive"][0]
    assert not browser.get("error") and browser["fa"] == mode["mode"] and browser["steps"] == mode["fund_steps"]
    if expected is not None:
        assert len(valid) == expected["qualified"] and mode["mode"] == expected["conditional"]
    pool = set(capture.base.names("first", plan))-{ETF}
    assert len(pool) == 19
    rows = []
    for side in SIDES:
        ordering = plan[side]
        eligible = [c for c in ordering if c in valid]
        if expected is not None:
            assert eligible[:10] == expected["groups"][side]
        result = ranking(ordering, status)
        nearest = result["critical"][0]
        assert eligible[:5] == result["names"] == browser[side]["a"]
        assert nearest["distance"] == browser[side]["nearest"]["steps"]
        assert any(v["id"] == nearest["code"] and v["price"] == nearest["nearest"] for v in browser[side]["ties"])
        missing = [c for c in eligible[:10] if c not in pool]
        names = " ".join(eligible[:5])
        rows.append(dict(stage=key, side=side, conditional=mode["mode"], fund=price, fund_steps=mode["fund_steps"],
                         qualified=len(valid), price_changes=sum(quotes[c]["close"] != refs[c] for c in ordering),
                         from_previous_out=" ".join(sorted(prior-valid)), from_previous_in=" ".join(sorted(valid-prior)),
                         from_early_out=" ".join(sorted(early-valid)) if early is not None else "",
                         from_early_in=" ".join(sorted(valid-early)) if early is not None else "",
                         rank=result["depth"], five=names, beyond19=" ".join(missing),
                         closest=nearest["code"], cents=nearest["cents"], distance=nearest["distance"],
                         alternate=nearest["nearest"], changed_0933=changed))
    return rows, valid


def changes(plan, refs, data, cross):
    changes = []
    for c in plan["dip"]:
        early = data["early"][c]
        ten = data["morning"][0][c]
        valid = [q["volume"] > 0 and 3 < q["close"] < 90 and
                 abs(Fraction(q["close"])/Fraction(refs[c])-1) < Fraction(93, 1000)
                 for q in (early, ten, cross[c])]
        if len(set(valid)) != 1:
            changes.append(dict(code=c, dip=plan["dip"].index(c)+1, jump=plan["jump"].index(c)+1,
                                previous=refs[c], early=early["close"], minute=ten["close"], five=cross[c]["close"],
                                early_ok=valid[0], minute_ok=valid[1], five_ok=valid[2]))
    return changes


def book_times(data):
    rows = []
    for stage, tag in (("first", "10:10"), ("second", "10:11")):
        quotes = data[stage]["rows"]
        assert len(quotes) == 19
        for c, r in quotes.items():
            assert r["end"][11:16] == tag and r["day"] == capture.DAY
            if r["status"] == "prior":
                assert r["tag"][:5] < tag
            if r["status"] == "ok":
                assert r["tag"][:5] == tag
            rows.append(dict(stage=stage, code=c, venue=r["venue"], tag=r["tag"],
                             received=r["end"][11:26], status=r["status"]))
    return rows


def sizes(data, report):
    first = data["first"]
    second = data["second"]
    assert set(first["values"]) == set(second["values"]) and len(first["values"]) == 20
    assert all(x == second["values"][c] for c, x in first["values"].items())
    assert not report["second"]["changes"]
    comparisons = capture.review271.compare(first, second)
    assert report["second"]["comparable"] == sum(r["status"] == "ok" for r in comparisons.values())
    rows = []
    for side in SIDES:
        trial = report["second"][side]
        assert trial["hypothetical"] and trial["status"] == "calculated"
        assert len(trial["evidence"]) == trial["slots"] == 5
        for c, r in trial["evidence"].items():
            a = first["rows"][c]
            b = second["rows"][c]
            assert r["book_status"] == a["status"]
            if "second_covered" in r:
                assert a["status"] == b["status"] == comparisons[c]["status"] == "ok"
            rows.append(dict(side=side, hypothetical=1, code=c, shares=r["shares"], first=a["status"],
                             second=b["status"], first_top=r.get("top", ""), first_five=r.get("covered", ""),
                             repeat_five=r.get("second_covered", "")))
    return rows


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    config = load()
    plan = config[0]
    refs = config[1]
    data = config[2]
    report = config[3]
    html = page(dict(trials=[], archive=[], fund=[]))["plan"]
    assert html["ref"] == grid(refs[ETF], 1000)
    assert len(html["stocks"]) == 105
    for code, _, a, b, ref in html["stocks"]:
        assert grid(refs[code], 100) == ref and plan["dip"][a-1] == plan["jump"][b-1] == code
    prior = {c for c in refs if c != ETF and 3 < refs[c] < 90}
    previous = {c: dict(close=x, volume=1) for c, x in refs.items()}
    base = measure(plan, refs, "previous", previous, prior, None, None, "", html)
    assert base[1] == prior
    early = measure(plan, refs, "0933", data["early"], prior, None, report["early"], "", html)
    folder = capture.folder("morning")
    revised = check_previous(folder, data["early"])
    q = extract(capture.DAY, folder, refs)
    primary = data["morning"][0]
    assert all(v["price"] == float(primary[c]["close"]) and v["volume"] == primary[c]["volume"] for c, v in q.items())
    other = {c: dict(primary[c], close=Decimal(str(r["other"]))) for c, r in q.items()}
    t = measure(plan, refs, "1000_minute", primary, prior, early[1], report["morning"], revised, html)
    f = measure(plan, refs, "1000_five", other, prior, early[1], report["morning"]["five"], revised, html)
    assert sum(primary[c]["close"] != other[c]["close"] for c in refs) == report["morning"]["different_prices"]
    summary = base[0]+early[0]+t[0]+f[0]
    books = sizes(data, report)
    times = events(report)
    shifted = changes(plan, refs, data, other)
    tags = book_times(data)
    if shifted:
        save("changes", shifted)
    save("tags", tags)
    save("stages", times)
    save("ranks", summary)
    save("book", books)
    print("verified", sum(r["count"] for r in times), "records, quote revisions", revised or "none")
    print("book matches", report["first"]["same"], report["second"]["same"], report["second"]["comparable"])
    print("qualifications different at ten", sorted(t[1]^f[1]))


if __name__ == "__main__":
    main()
