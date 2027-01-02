# -*- coding: utf-8 -*-
# python Stragety/Impulse/edges337.py  V337.md。历史空仓首批边界，V312原模拟、精算包及V314压力计算核对。
# 仅研究机离线运算，联合压力只检查资金公式，不写入PAPER程序。
from io import BytesIO
from types import ModuleType
from zipfile import ZipFile

from bundle_round312 import filename
from capital332 import CAPITALS, OFFSETS, POLICIES
from check_lots333 import inputs, requests
from exact337 import OUT, package
from gap320 import native
from lots333 import Lots, money
from paired_pool307 import read
from reference331 import save


def models():
    cents = 5000000
    module = ModuleType("precision")
    checker = ModuleType("audit")
    with ZipFile(BytesIO(package(cents))) as outer:
        exec(compile(outer.read(filename(cents)+".py"), "entry", "exec"), module.__dict__)
        with ZipFile(BytesIO(outer.read("Review312.pyz"))) as review:
            exec(compile(review.read("paper_review296.py"), "review", "exec"), checker.__dict__)
    return module, checker


def for_cash(engine, date, mode, quotes, cents):
    engine.CAPITAL_FEN = cents
    engine.INITIAL_CASH = cents/100
    state = dict(day=date, exposure=.5 if mode == "dip" else 1., targets=list(quotes), opening={},
                 positions={}, orders={}, refill=False, exhausted=[], halt=False, last=40,
                 phase="hold", clock=dict(first=date), refs={c: r["ref"] for c, r in quotes.items()})
    proposals = engine.propose(state, 41, quotes, cents/100, {})
    values = dict.fromkeys(quotes, 0)
    values.update({o["code"]: o["qty"] for o in proposals})
    return values


def points(lots):
    cash = set()
    if lots.switch is not None:
        cash.update([lots.switch-1, lots.switch, lots.switch+1])
    for center in CAPITALS:
        for delta in OFFSETS:
            fixed = (center+delta)*100
            cash.add(fixed)
            low, high, _ = lots.interval(fixed)
            for amount in (low, high):
                if amount is not None:
                    cash.update(n for n in (amount-1, amount, amount+1) if n >= 0)
    return sorted(cash)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    old = native()
    engine, checker = models()
    rows = []
    diff = []
    for date, mode, quotes, parsed in inputs():
        prices = {c: v[0] for c, v in parsed.items()}
        volume = all(v[1] > 0 for v in parsed.values())
        for plan in POLICIES:
            joint = plan.name == "joint"
            lots = Lots(mode, parsed, plan.name)
            tests = points(lots)
            prior = next(r for r in read("V333_checks.csv")
                         if r["start"] == date and r["scenario"] == plan.name)
            extra_cent = int(0 in tests and 1 in tests)
            assert len(tests) == int(prior["points"])+extra_cent
            previous = len(diff)
            for cents in tests:
                expected = lots.interval(cents)[2]
                args = (cents, prices, volume, mode == "dip", joint)
                exact = engine.exact_first(*args)
                assert exact == checker.audit_first(*args)
                for c in prices:
                    assert min(exact[c], lots.caps[c]*100) == expected[c]
                if not joint:
                    assert for_cash(engine, date, mode, quotes, cents) == expected
                for label, model in (("V314", None), ("V312", old)):
                    if joint and model is not None:
                        continue
                    original = requests(date, mode, quotes, cents, plan, model)
                    for c in prices:
                        if original[c] != expected[c]:
                            diff.append(dict(start=date, scenario=plan.name, model=label, cash=money(cents),
                                             code=c, old=original[c], new=expected[c]))
            rows.append(dict(day=date, scenario=plan.name, samples=len(tests), extra_cent=extra_cent, changed=len(diff)-previous,
                             exact=len(tests), audit=len(tests), paper=0 if joint else len(tests)))
    expected = [(r["start"], r["scenario"], r["model"], r["cash"], r["code"], int(r["submitted"]), int(r["exact"]))
                for r in read("V333_differences.csv")]
    assert sorted(tuple(r.values()) for r in diff) == sorted(expected)
    assert len(rows) == 84 and sum(r["samples"]-r["extra_cent"] for r in rows) == 3190
    save("changes", diff, OUT)
    save("points", rows, OUT)
    print(len(rows), "groups", sum(r["paper"] for r in rows), "PAPER checks", len(diff), "legacy exceptions")


if __name__ == "__main__":
    run()
