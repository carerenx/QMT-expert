# 离线回测：python Stragety/Impulse/Impulse_v82_maintenance.py。无实盘入口，见 V82.md。
# 月初按上月末成交额不足1亿、60日相对增长倍数<0.8且低于MA120、缩量过半且低于MA120分别测试。
# 最多替换10只，同行备选20日成交额中位数≥1亿元，次月复评。原105股广度55/35%切换。
# V72 10点突破涨超3%、相对强度超1.10，续持须>0.88。弱市3/10日跌超3/5%后反弹最多8天。
# 名单移出时终止原目标。10:02起先卖，买卖各40分钟，参与上限5%，按成交连续记账。
# 续持对照：仅限制新目标，名单外旧持仓仍可按原规则续持和补仓。
# 附带检验：期初限制交易1或10股，对照不补位和固定同行补位，保留原开关。仅模拟可观察行情的交易限制。
from types import SimpleNamespace

import numpy as np
import pandas as pd

import main_core as core
from breadth_core import market
from validation_data import ROOT

OUT = ROOT / "v82"
PAIR = ROOT / "industry72"
CAPITAL = 100000
RULES = ("thin", "weak", "fade")


def load_market():
    pairs = pd.read_csv(PAIR/"members.csv", dtype=str, usecols=["reference","active"]).dropna()
    sectors = pd.read_csv(PAIR/"industries.csv", dtype=str).set_index("code").industry
    assert len(pairs) == 102 and pairs.active.is_unique and pairs.reference.is_unique
    assert sectors.loc[pairs.active].tolist() == sectors.loc[pairs.reference].tolist()
    base = market("A")
    assert base.days[0] == pd.Timestamp("2020-01-02") and base.days[-1] == pd.Timestamp("2026-08-06")
    assert len(base.days) == 1598 and len(base.codes) == 106
    assert [c for c in base.codes if c in set(pairs.reference)] == pairs.reference.tolist()
    all_codes = base.codes + pairs.active.tolist()
    assert len(set(all_codes)) == 208
    m = SimpleNamespace(days=base.days, codes=all_codes)
    fields = ["bars","reference","close","split","pay","div","levies","adjusted","amount"]
    for field in fields:
        sample = np.asarray(getattr(base, field))
        axis = 2 if field in ("bars","levies") else 1
        shape = list(sample.shape)
        shape[axis] = len(all_codes)
        setattr(m, field, np.empty(shape, dtype=sample.dtype))
    seen = set()
    for label in "ABCDEF":
        stock = base if label == "A" else market(label)
        assert stock.days.equals(base.days)
        np.testing.assert_array_equal(base.bars[:, :, 0], stock.bars[:, :, 0])
        for j, code in enumerate(stock.codes):
            if code not in all_codes or (label != "A" and j == 0):
                continue
            assert code not in seen
            seen.add(code)
            dest = all_codes.index(code)
            for field in fields:
                array = np.asarray(getattr(stock, field))
                values = getattr(m, field)
                if field in ("bars","levies"):
                    values[:, :, dest] = array[:, :, j]
                else:
                    values[:, dest] = array[:, j]
        print(label, len(seen), flush=True)
        del stock
    assert seen == set(all_codes)
    m.adjusted = pd.DataFrame(m.adjusted)
    m.amount = pd.DataFrame(m.amount)
    m.orig = np.array([m.codes.index(c) for c in pairs.reference])
    m.alt = np.arange(106, len(m.codes))
    return base, m


def monthly(m):
    # Each entry uses completed sessions strictly before its effective month.
    decisions = []
    for first in np.flatnonzero(~m.days.to_period("M").duplicated()):
        if m.days[first].year < 2021:
            continue
        end = int(m.days.searchsorted(m.days[first] + pd.offsets.MonthBegin(1)))
        price = m.adjusted.iloc[first-120:first].to_numpy()
        turnover = m.amount.iloc[first-120:first].to_numpy()
        short = np.median(turnover[-20:], axis=0)
        long = np.median(turnover, axis=0)
        ratio = np.divide(short, long, out=np.full_like(short, np.inf), where=long>0)
        relative = price[-1]/price[-61]
        relative = relative/relative[0]
        below = price[-1] < price.mean(axis=0)
        eligible = short[m.alt] >= 1e8
        metrics = {"thin":np.where(short<1e8, short, np.inf),
                   "weak":np.where(below & (relative<.8), relative, np.inf),
                   "fade":np.where(below & (ratio<.5), ratio, np.inf)}
        entry = dict(first=first, end=end, eligible=eligible)
        for name, score in metrics.items():
            valid = np.where(eligible, score[m.orig], np.inf)
            order = np.argsort(valid, kind="stable")[:10]
            entry[name] = order[np.isfinite(valid[order])]
        decisions.append(entry)
    return decisions


def membership(m, decisions, rule, removal=False, random_order=None):
    active = np.zeros((len(m.days), len(m.codes)), dtype=bool)
    active[:, 1:106] = True
    for month in decisions:
        ids = month[rule]
        if random_order is not None:
            eligible = random_order[month["eligible"][random_order]]
            ids = eligible[:len(ids)]
        window = slice(month["first"], month["end"])
        active[window, m.orig[ids]] = False
        if not removal:
            active[window, m.alt[ids]] = True
    return active


class Engine:
    def __init__(self, base, m):
        source = core.Release(base)
        source.initialize()
        model = core.Release(m)
        model.gates["wide20"] = source.gates["wide20"]
        model.initialize()
        self.gate = source.gates["wide20"]
        self.trigger = source.trigger
        strength = model.strength((5,10,20))
        self.hold = model.mask & (strength>.88) & self.gate[:, None]
        self.breakout = np.where(model.liquid & (model.bounce>1.03) & (strength>1.1), strength, -1.)
        self.rebound = np.where(model.liquid & (model.bounce>.97), model.bounce**1.5/model.past[5], -1.)
        self.slots = np.arange(106)
        self.orig = m.orig
        self.alt = m.alt

    def plan(self, active, retain=False):
        # Preserve original tie order even when the replacement's actual index differs.
        slots = np.tile(self.slots, (len(active), 1))
        slots[:, self.orig] = np.where(active[:, self.alt], self.alt, self.orig)
        days = np.arange(len(active))
        scores = np.where(active, self.breakout, -1.)
        bounce = np.where(active, self.rebound, -1.)
        best = slots[days, np.take_along_axis(scores, slots, axis=1).argmax(axis=1)]
        target = np.where(self.gate & (scores[days, best]>0), best, -1)
        result = np.full((len(days), active.shape[1]+2), -1, dtype=np.int16)
        keep = self.hold if retain else active & self.hold
        result[:, :-2] = np.where(keep, np.arange(active.shape[1]), target[:,None])
        result[:, -2] = target
        result[:, -1] = 30
        pick = slots[days, np.take_along_axis(bounce, slots, axis=1).argmax(axis=1)]
        resume = 0
        for i in np.flatnonzero(self.trigger & (pick>0)):
            if i < resume:
                continue
            j = pick[i]
            end = i
            while end < min(i+8,len(active)) and not self.gate[end] and (retain or active[end,j]):
                end += 1
            result[i:end, :-1] = j
            if retain:
                for day in range(i, end):
                    if not active[day, j]:
                        result[day, :-1] = -1
                        result[day, j] = j
            resume = end
        return result


def metrics(m, plan, start, stop=None):
    nav = core.replay(m, plan, start, CAPITAL, 40, "normal", stop=stop,
                      execution="directional", participation=.05, return_curve=True)
    years = (nav.index[-1]-m.days[m.days.get_loc(nav.index[0])-1]).days/365.25
    path = np.r_[CAPITAL, nav]
    return {"cagr":(path[-1]/CAPITAL)**(1/years)-1, "dd":(path/np.maximum.accumulate(path)-1).min()}


def evaluate(m, engine, active, name, save=True, retain=False):
    plan = engine.plan(active, retain)
    row = dict(name=name, **metrics(m, plan, 2021))
    late = metrics(m, plan, 2024)
    row["late"] = late["cagr"]
    row["late_dd"] = late["dd"]
    if save:
        row["early"] = metrics(m, plan, 2021, m.days.searchsorted("2024"))["cagr"]
        for case in ("normal","adverse"):
            stats = core.execute(m, plan, OUT/name, 40, .05, scenario=case)
            row[case] = stats["cagr"]
            if case == "normal":
                np.testing.assert_allclose(row["cagr"], stats["cagr"])
                row["fees"] = stats["fees"]
                row["fills"] = stats["trades"]
    return row


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    markets = load_market()
    base = markets[0]
    m = markets[1]
    schedule = monthly(m)
    assert len(schedule) == 68
    validate_calendar(m, schedule)
    engine = Engine(base, m)
    fixed = membership(m, [], "thin")
    plan = engine.plan(fixed)
    prior = core.fixed(base)
    np.testing.assert_array_equal(plan[:, :106], prior[:, :106])
    np.testing.assert_array_equal(plan[:, -2:], prior[:, -2:])
    rows = [evaluate(m, engine, fixed, "original")]
    for file in (OUT/"original").glob("*.csv"):
        assert file.read_bytes() == (ROOT/"v72"/"fixed"/file.name).read_bytes()
    continuation = []
    np.testing.assert_array_equal(engine.plan(fixed, True)[:, :106], prior[:, :106])
    changes = []
    stats = []
    for rule in RULES:
        for month in schedule:
            i = month["first"]
            last = month["end"]-1
            stats.append(dict(rule=rule, date=m.days[i], count=len(month[rule])))
            for j in month[rule]:
                old = m.orig[j]
                new = m.alt[j]
                growth = m.adjusted.iloc[last]/m.adjusted.iloc[i-1]-1
                changes.append(dict(rule=rule, date=m.days[i], through=m.days[last], old=m.codes[old],
                                    new=m.codes[new], original=growth[old], backup=growth[new]))
        for remove in (False, True):
            active = membership(m, schedule, rule, remove)
            key = rule+"_drop" if remove else rule
            rows.append(evaluate(m, engine, active, key))
            continuation.append(evaluate(m, engine, active, key+"_hold", retain=True))
            print(key, rows[-1]["cagr"], continuation[-1]["cagr"], flush=True)
    pd.DataFrame(continuation).to_csv(OUT/"continuation.csv", index=False)
    pd.DataFrame(rows).to_csv(OUT/"results.csv", index=False)
    pd.DataFrame(stats).to_csv(OUT/"counts.csv", index=False)
    pd.DataFrame(changes).to_csv(OUT/"changes.csv", index=False)
    controls = []
    rng = np.random.default_rng(82001)
    for k in range(30):
        permutation = rng.permutation(len(m.orig))
        for rule in RULES:
            random = membership(m, schedule, rule, random_order=permutation)
            assert np.array_equal(random[:,106:].sum(axis=1), membership(m, schedule, rule)[:,106:].sum(axis=1))
            controls.append(evaluate(m, engine, random, rule+"_"+str(k), False))
    pd.DataFrame(controls).to_csv(OUT/"controls.csv", index=False)

    forced_test(m, engine, fixed)


def validate_calendar(m, schedule):
    previous = m.adjusted.shift()
    amount = m.amount.shift()
    short = amount.rolling(20).median()
    relative = previous/previous.shift(60)
    relative = relative.div(relative[0], axis=0)
    below = previous < previous.rolling(120).mean()
    ratio = short/amount.rolling(120).median()
    scores = {"thin":short.where(short<1e8),
              "weak":relative.where((relative<.8) & below),
              "fade":ratio.where((ratio<.5) & below)}
    cursor = m.days.searchsorted("2021")
    for month in schedule:
        i = month["first"]
        assert i == cursor
        cursor = month["end"]
        for key, score in scores.items():
            values = score.iloc[i, m.orig].reset_index(drop=True)
            valid = short.iloc[i, m.alt].reset_index(drop=True) >= 1e8
            expected = values.where(valid).dropna().nsmallest(10).index.to_numpy()
            np.testing.assert_array_equal(month[key], expected)
    assert cursor == len(m.days)


def forced_test(m, engine, fixed):
    rng = np.random.default_rng(82002)
    cases = [[i] for i in range(len(m.orig))]
    cases.extend(rng.choice(len(m.orig), 10, replace=False).tolist() for _ in range(30))
    rows = []
    for year in [2021, 2024]:
        start = m.days.searchsorted(str(year))
        for k, group in enumerate(cases):
            row = dict(year=year, case=k, size=len(group),
                       old=" ".join(m.codes[j] for j in m.orig[group]),
                       new=" ".join(m.codes[j] for j in m.alt[group]))
            active = fixed.copy()
            active[start:, m.orig[group]] = False
            for label in ("drop", "replace"):
                if label == "replace":
                    active[start:, m.alt[group]] = True
                plan = engine.plan(active)
                assert not np.isin(plan[start:, :-1], m.orig[group]).any()
                info = metrics(m, plan, year)
                row[label] = info["cagr"]
                row[label+"_dd"] = info["dd"]
                row[label+"_adverse"] = core.replay(m, plan, year, CAPITAL, 40, "adverse",
                                                     execution="directional", participation=.05)
            rows.append(row)
        print("forced", year, len(rows), flush=True)
    pd.DataFrame(rows).to_csv(OUT/"forced.csv", index=False)


if __name__ == "__main__":
    run()
