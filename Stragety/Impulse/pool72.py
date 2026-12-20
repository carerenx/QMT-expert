# 离线检查：python Stragety/Impulse/pool72.py。补充检查追加 --diagnose。无实盘入口。详见 V72_pool.md。
# V72 主板 10 点广度 55/35% 切换。强市早盘涨超 3%、相对强度超 1.10，跌至 0.88 退出续持。
# 弱市 3/10 日跌超 3/5% 时选早盘增长倍数超 0.97 的反弹股，最长 8 天。每侧 40 分钟，参与率 5%。
# 以事前一年量价特征匹配原池，比较固定、部分替换、逐年重配与随机对照。
# 行业诊断：python Stragety/Impulse/pool72.py --industry。按 2020 年三季度行业大类匹配，详见 V72_industry.md。
# 行业归因：上述检查生成名单后运行 python Stragety/Impulse/pool72.py --channels，互换广度与普跌开关。
# 换股敏感性：在 --industry 之后运行 python Stragety/Impulse/pool72.py --maintenance，比较保留或重算市场开关。
# 完整 105 股：在 --maintenance 后运行 python Stragety/Impulse/pool72.py --full，另测买高卖低。
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

import main_core as core
from breadth_core import market
from validation_data import ROOT

OUT = ROOT / "pool72"
YEARS = range(2021, 2027)
CAPITAL = 100000


class Columns:
    """Keep the original minute matrices and translate stock indices on demand."""
    def __init__(self, matrices, locations):
        self.matrices = matrices
        self.locations = locations

    def __getitem__(self, key):
        col = key[2]
        if isinstance(col, slice):
            return np.stack([self.matrices[k][key[:2] + (j,) + key[3:]]
                             for k, j in self.locations[col]], axis=sum(isinstance(x, slice) for x in key[:2]))
        k = self.locations[col][0]
        j = self.locations[col][1]
        return self.matrices[k][key[:2] + (j,) + key[3:]]


class Universe:
    def __init__(self):
        self.sources = []
        self.index = {}
        for label in "ABCDEF":
            m = market(label)
            assert m.days.min() >= pd.Timestamp("2020-01-01")
            assert len(m.days) == 1598 and str(m.days[-1].date()) == "2026-08-06"
            if self.sources:
                assert self.sources[0].days.equals(m.days)
                np.testing.assert_array_equal(m.bars[:, :, 0], self.sources[0].bars[:, :, 0])
            for j, code in enumerate(m.codes):
                if j or not self.sources:
                    assert code not in self.index
                    self.index[code] = (len(self.sources), j)
            self.sources.append(m)
            print(label, len(m.codes)-1, flush=True)
        self.original = self.sources[0].codes[1:]
        self.other = list(self.index)[106:]
        assert len(self.original) == 105 and len(self.other) == 610
        assert not set(self.original).intersection(self.other)

    def subset(self, codes):
        assert len(codes) == len(set(codes)) and len(codes) in (50, 102, 105)
        m = SimpleNamespace(days=self.sources[0].days, codes=["510300"] + list(codes))
        columns = [self.index[c] for c in m.codes]
        m.bars = Columns([x.bars for x in self.sources], columns)
        for field in ["adjusted", "amount", "reference", "split", "pay", "div", "close", "levies"]:
            data = [np.asarray(getattr(x, field)) for x in self.sources]
            values = np.stack([data[k][..., j] for k, j in columns], axis=-1)
            setattr(m, field, pd.DataFrame(values) if field in ("adjusted", "amount") else values)
        return m

    def feature_table(self, year):
        frames = []
        for m in self.sources:
            idx = np.flatnonzero(m.days.year == year-1)
            assert len(idx) >= 230 and m.days[idx[-1]].year < year
            prices = m.adjusted.iloc[idx]
            returns = np.log(prices).diff()
            early = m.bars[idx, 30, :, 3] / m.bars[idx, 1, :, 0]
            features = pd.DataFrame({
                "amount": np.log(m.amount.iloc[idx].median()),
                "price": np.log(np.median(m.close[idx], axis=0)),
                "vol": returns.std(),
                "corr": returns.corrwith(returns[0]),
                "growth": np.log(prices.iloc[-1]/prices.iloc[0]),
                "breakout": (early > 1.03).mean(axis=0)
            })
            features.index = m.codes
            frames.append(features.iloc[1:])
        f = pd.concat(frames)
        assert np.isfinite(f).all().all()
        return f

    def features(self, year):
        f = self.feature_table(year)
        f.to_csv(OUT / f"features{year-1}.csv", index_label="code")
        z = (f-f.mean())/f.std()
        distance = np.linalg.norm(z.loc[self.original].values[:, None] - z.loc[self.other].values, axis=2)
        matches = np.zeros(105, dtype=int)
        for i in np.argsort(-distance.min(axis=1), kind="stable"):
            matches[i] = distance[i].argmin()
            distance[:, matches[i]] = np.inf
        matched = [self.other[i] for i in matches]
        liquid = f.loc[self.other].nlargest(105, "amount").index.tolist()
        balance = pd.DataFrame({name:z.loc[codes].mean() for name, codes in
                                dict(A=self.original, matched=matched, liquid=liquid, others=self.other).items()})
        balance.to_csv(OUT / f"balance{year}.csv")
        return matched, liquid


def simulate(m, plan, start, end=None, scenario="normal"):
    stop = None if end is None else m.days.searchsorted(str(end))
    return core.replay(m, plan, start, CAPITAL, 40, scenario, stop=stop,
                       return_curve=True, execution="directional", participation=.05)


def stats(m, nav):
    years = (nav.index[-1] - m.days[m.days.get_loc(nav.index[0])-1]).days/365.25
    path = np.r_[CAPITAL, nav]
    return (path[-1]/CAPITAL)**(1/years)-1, (path/np.maximum.accumulate(path)-1).min()


def evaluate(u, name, codes, rows):
    m = u.subset(codes)
    plan = core.fixed(m)
    assert np.all(plan[:, -1] == 30)
    nav = simulate(m, plan, 2021)
    row = dict(pool=name, codes=" ".join(codes))
    full = stats(m, nav)
    row["cagr"] = full[0]
    row["dd"] = full[1]
    row["early"] = stats(m, nav.loc[:"2023"])[0]
    late = stats(m, simulate(m, plan, 2024))
    row["late"] = late[0]
    row["late_dd"] = late[1]
    for year in YEARS:
        row[str(year)] = simulate(m, plan, year, year+1).iloc[-1]/CAPITAL-1
    if name in ("A", "match", "liquid"):
        for scenario in ("normal", "adverse"):
            result = core.execute(m, plan, OUT/name, 40, .05, scenario=scenario)
            row[scenario] = result["cagr"]
        assert np.isclose(row["normal"], row["cagr"])
        if name == "A":
            for suffix in (".csv", "_nav.csv"):
                file = "2021_100000_40_normal"+suffix
                assert (OUT/name/file).read_bytes() == (ROOT/"v72"/"fixed"/file).read_bytes()
    rows.append(row)
    if len(rows) % 10 == 0 or len(rows) <= 3:
        print(name, row["cagr"], row["late"], flush=True)
        pd.DataFrame(rows).to_csv(OUT/"fixed.csv", index=False)


def run():
    OUT.mkdir(exist_ok=True)
    u = Universe()
    if "--full" in sys.argv:
        full_test(u)
        return
    if "--maintenance" in sys.argv:
        maintenance(u)
        return
    if "--channels" in sys.argv:
        channels(u)
        return
    if "--industry" in sys.argv:
        industry_test(u)
        return
    if "--diagnose" in sys.argv:
        diagnose(u)
        return
    rows = []
    rng = np.random.default_rng(72082)
    selected = u.features(2021)
    matched = selected[0]
    liquid = selected[1]
    evaluate(u, "A", u.original, rows)
    evaluate(u, "match", matched, rows)
    evaluate(u, "liquid", liquid, rows)
    annual = []
    for year in YEARS:
        current = matched if year == 2021 else u.features(year)[0]
        m = u.subset(current)
        plan = core.fixed(m)
        values = {"year":year, "codes":" ".join(current)}
        for case in ["normal", "adverse"]:
            nav = simulate(m, plan, year, year+1, case)
            values[case] = nav.iloc[-1]/CAPITAL-1
            values[case+"_dd"] = stats(m, nav)[1]
        annual.append(values)
    pd.DataFrame(annual).to_csv(OUT/"annual.csv", index=False)
    for i in range(50):
        evaluate(u, f"random_{i}", list(rng.choice(u.other, 105, replace=False)), rows)
    for size in (10, 26, 53):
        for i in range(20):
            codes = u.original.copy()
            for j in rng.choice(105, size, replace=False):
                codes[j] = matched[j]
            evaluate(u, f"swap{size}_{i}", codes, rows)
    table = pd.DataFrame(rows).set_index("pool")
    table.to_csv(OUT/"fixed.csv")
    random = table.filter(regex="^random_", axis=0)
    trials = []
    for year in range(2023, 2027):
        panel = random[[str(year-2), str(year-1)]]
        past = (panel+1).prod(axis=1)-1
        winner = past.idxmax()
        nxt = random[str(year)]
        trials.append(dict(year=year, winner=winner, past=past.max(), following=nxt[winner],
                           top10=nxt[past.nlargest(10).index].median(), median=nxt.median(),
                           rank_corr=past.rank().corr(nxt.rank())))
    pd.DataFrame(trials).to_csv(OUT/"persistence.csv", index=False)
    print(pd.DataFrame(trials))


def attribution(u):
    m = u.sources[0]
    root = OUT/"A"/"2021_100000_40_normal"
    fills = pd.read_csv(str(root)+".csv", dtype={"code":str}, parse_dates=["date"])
    nav = pd.read_csv(str(root)+"_nav.csv", index_col=0, parse_dates=[0]).nav
    previous = nav.shift(fill_value=CAPITAL)
    profit = pd.DataFrame(0., index=nav.index, columns=m.codes)
    grouped = dict(list(fills.groupby("date")))
    shares = np.zeros(len(m.codes))
    for day in nav.index:
        i = m.days.get_loc(day)
        pnl = shares*(m.div[i] - m.close[i-1])
        shares = np.floor(shares*m.split[i]+1e-8)
        if day in grouped:
            for order in grouped[day].itertuples():
                j = m.codes.index(order.code)
                shares[j] += order.qty
                pnl[j] -= order.qty*order.price+order.fee
        profit.loc[day] = pnl + shares*m.close[i]
    np.testing.assert_allclose(profit.sum(axis=1), nav-previous, atol=1e-6)
    factor = np.log(nav/previous)/(nav-previous).replace(0, np.nan)
    log_parts = profit.mul(factor.fillna(1/previous), axis=0)
    np.testing.assert_allclose(log_parts.sum().sum(), np.log(nav.iloc[-1]/CAPITAL))
    summary = pd.DataFrame({"early":log_parts.loc[:"2023"].sum(), "late":log_parts.loc["2024":].sum()})
    summary.drop("510300").to_csv(OUT/"attribution.csv", index_label="code")


def diagnose(u):
    attribution(u)
    features = pd.read_csv(OUT/"features2020.csv", dtype={"code":str}, index_col="code")
    z = (features-features.mean())/features.std()
    left = z.loc[u.original].values
    right = z.loc[u.other].values
    dist = np.linalg.norm(left[:, None]-right, axis=2)
    turnover = features.amount.loc[u.original].values[:, None] - features.amount.loc[u.other].values
    dist[np.abs(turnover)>np.log(1.2)] = np.inf
    a = []
    b = []
    for _ in range(50):
        assert np.isfinite(dist.min())
        i = int(dist.argmin() // dist.shape[1])
        j = int(dist.argmin() % dist.shape[1])
        a.append(u.original[i])
        b.append(u.other[j])
        dist[i, :] = np.inf
        dist[:, j] = np.inf
    panels = []
    for source in u.sources:
        returns = np.log(source.adjusted.loc[source.days.year == 2020]).diff().iloc[:, 1:]
        returns.columns = source.codes[1:]
        panels.append(returns)
    corr = pd.concat(panels, axis=1).corr().loc[u.original, u.other].to_numpy(copy=True)
    similar = [""]*105
    for i in np.argsort(corr.max(axis=1), kind="stable"):
        j = corr[i].argmax()
        similar[i] = u.other[j]
        corr[:, j] = -np.inf
    tests = {"tightA":a, "tightB":b, "corr":similar}
    results = []
    for name, codes in tests.items():
        m = u.subset(codes)
        plan = core.fixed(m)
        row = dict(pool=name, codes=" ".join(codes))
        for case in ("normal", "adverse"):
            row[case] = core.execute(m, plan, OUT/name, 40, .05, scenario=case)["cagr"]
        nav = simulate(m, plan, 2021)
        row["dd"] = stats(m, nav)[1]
        row["early"] = stats(m, nav.loc[:"2023"])[0]
        row["late"] = stats(m, simulate(m, plan, 2024))[0]
        results.append(row)
    pd.DataFrame({k:z.loc[v].mean() for k, v in tests.items()}).to_csv(OUT/"tight_balance.csv")
    df = pd.DataFrame(results)
    df.to_csv(OUT/"diagnostics.csv", index=False)
    print(df.drop(columns="codes"))


def industry_test(u):
    dest = ROOT / "industry72"
    sectors = pd.read_csv(dest/"industries.csv", dtype=str).set_index("code")
    assert sectors.index.is_unique and len(sectors) == 4025
    universe = u.original + u.other
    group = sectors.loc[universe, "industry"]
    assert group.notna().all()
    features = u.feature_table(2021)
    assert features.index.tolist() == universe and np.isfinite(features).all().all()
    features.to_csv(dest/"features.csv", index_label="code")
    z = (features-features.mean())/features.std()
    amount = features.amount
    external = group.loc[u.other]
    available = set(external)
    original = [c for c in u.original if group[c] in available]
    assert len(original) == 102
    rng = np.random.default_rng(72083)
    pools = {"reference":original}
    for k in ["active", "nearest"]+[f"random{i}" for i in range(50)]:
        pairs = {}
        for sector, subset in group.loc[original].groupby(group.loc[original]):
            codes = amount.loc[subset.index].sort_values(ascending=False).index.tolist()
            other = external[external == sector].index.tolist()
            assert len(other) >= len(codes)
            if k == "nearest":
                distances = np.linalg.norm(z.loc[codes].values[:, None]-z.loc[other].values, axis=2)
                for i in np.argsort(-distances.min(axis=1), kind="stable"):
                    j = int(distances[i].argmin())
                    pairs[codes[i]] = other[j]
                    distances[:, j] = np.inf
            else:
                pick = amount.loc[other].nlargest(len(codes)).index if k == "active" else rng.choice(other, len(codes), replace=False)
                pairs.update(zip(codes, pick))
        pools[k] = [pairs[c] for c in original]
        assert not set(pools[k]).intersection(u.original)
    for size in [10, 26]:
        for side in ["low", "high"]:
            chosen = amount.loc[original].sort_values(ascending=side=="low").index[:size]
            pools[f"{side}{size}"] = [b if a in chosen else a for a, b in zip(original, pools["active"])]
    for name, names in [("independent", universe), ("outside", u.other)]:
        rank = amount.loc[names].groupby(group.loc[names]).rank(ascending=False, method="first")
        table = pd.DataFrame({"rank":rank, "amount":amount.loc[names]})
        pools[name] = table.sort_values(["rank","amount"], ascending=[True,False]).index[:105].tolist()
    replacement = np.random.default_rng(72084)
    for count in [10, 26]:
        for trial in range(30):
            chosen = set(replacement.choice(original, count, replace=False))
            pools[f"swap{count}_{trial}"] = [b if a in chosen else a for a, b in zip(original, pools["active"])]
    for sector in sorted(group.loc[original].unique()):
        pools["sector"+sector] = [b if group[a] == sector else a for a, b in zip(original, pools["active"])]
    for codes in pools.values():
        if len(codes) == 102:
            assert group.loc[codes].tolist() == group.loc[original].tolist()
    pd.DataFrame({key:pd.Series(value) for key,value in pools.items()}).to_csv(dest/"members.csv", index=False)
    rows = []
    for key, codes in pools.items():
        m = u.subset(codes)
        plan = core.fixed(m)
        nav = simulate(m, plan, 2021)
        full = stats(m, nav)
        late = stats(m, simulate(m, plan, 2024))
        record = dict(pool=key, n=len(codes), overlap=len(set(codes).intersection(u.original)),
                      cagr=full[0], dd=full[1], early=stats(m, nav.loc[:"2023"])[0],
                      late=late[0], late_dd=late[1])
        if not key.startswith(("random", "swap", "sector")):
            for case in ("normal","adverse"):
                result = core.execute(m, plan, dest/key, 40, .05, scenario=case)
                record[case] = result["cagr"]
            np.testing.assert_allclose(record["normal"], record["cagr"])
            print(key, full, late, flush=True)
        rows.append(record)
    summary = pd.DataFrame(rows).set_index("pool")
    summary.to_csv(dest/"results.csv")
    print(summary.loc[summary.index.str.startswith("random"), ["cagr","dd","early","late"]].describe())


def market_switch(m):
    model = core.Release(m)
    model.initialize()
    return model.gates["wide20"], model.trigger


def channels(u):
    dest = ROOT/"industry72"
    members = pd.read_csv(dest/"members.csv", dtype=str)
    assert len(members.columns) == 146
    reference = u.subset(members.reference.dropna().tolist())
    baseline = market_switch(reference)
    rows = []
    for name in members:
        if name not in ("reference", "active", "nearest") and not name.startswith("sector"):
            continue
        alternate = u.subset(members[name].dropna().tolist())
        updated = market_switch(alternate)
        setups = {"both":(alternate, updated), "only_stocks":(alternate, baseline),
                  "only_switch":(reference, updated)}
        for variant, pair in setups.items():
            m = pair[0]
            signal = pair[1]
            model = core.Release(m)
            model.gates["wide20"] = signal[0]
            model.initialize()
            model.trigger = signal[1]
            plan = model.release(model.selections(.97, 1.5), 8, 0)
            if variant == "both" or name == "reference":
                np.testing.assert_array_equal(plan, core.fixed(m))
            full = stats(m, simulate(m, plan, 2021))
            late = stats(m, simulate(m, plan, 2024))
            rows.append(dict(pool=name, variant=variant, cagr=full[0], dd=full[1], late=late[0],
                             gate_changes=int(((baseline[0] != signal[0]) & (m.days.year >= 2021)).sum())))
    df = pd.DataFrame(rows)
    df.to_csv(dest/"channels.csv", index=False)
    print(df.head(9).round(4), flush=True)


def maintenance(u):
    dest = ROOT/"industry72"
    members = pd.read_csv(dest/"members.csv", dtype=str)
    source = members.reference.dropna().tolist()
    active = members.active.dropna().tolist()
    baseline = market_switch(u.subset(source))
    seed = np.random.default_rng(72085)
    sets = {name: members[name].dropna().tolist() for name in members if name.startswith("swap")}
    for i in range(30):
        chosen = set(seed.choice(source, 18, replace=False))
        sets[f"swap18_{i}"] = [b if a in chosen else a for a, b in zip(source, active)]
    rows = []
    for name, codes in sets.items():
        m = u.subset(codes)
        model = core.Release(m)
        model.gates["wide20"] = baseline[0]
        model.initialize()
        model.trigger = baseline[1]
        locked = model.release(model.selections(.97, 1.5), 8, 0)
        row = dict(pool=name, count=len(set(codes)-set(source)), codes=" ".join(codes))
        for label, plan in [("updated", core.fixed(m)), ("locked", locked)]:
            full = stats(m, simulate(m, plan, 2021))
            row[label] = full[0]
            row[label+"_dd"] = full[1]
            row[label+"_late"] = stats(m, simulate(m, plan, 2024))[0]
        rows.append(row)
    frame = pd.DataFrame(rows)
    frame.to_csv(dest/"maintenance.csv", index=False)
    print(frame.groupby("count").median(numeric_only=True).to_string())


def full_test(u):
    dest = ROOT/"industry72"
    members = pd.read_csv(dest/"members.csv", dtype=str)
    source = members.reference.dropna().tolist()
    partial = pd.read_csv(dest/"maintenance.csv", index_col="pool")
    assert len(partial) == 90
    original = u.subset(u.original)
    baseline = market_switch(original)
    rows = []
    for name, codes in [("original", source)]+[(k, v.split()) for k, v in partial.codes.items()]:
        replacement = dict(zip(source, codes, strict=True))
        full_codes = [replacement.get(c, c) for c in u.original]
        m = u.subset(full_codes)
        model = core.Release(m)
        model.gates["wide20"] = baseline[0]
        model.initialize()
        model.trigger = baseline[1]
        locked = model.release(model.selections(.97, 1.5), 8, 0)
        updated = core.fixed(m)
        if name == "original":
            np.testing.assert_array_equal(updated, locked)
        row = dict(pool=name, count=len(set(full_codes)-set(u.original)), codes=" ".join(full_codes))
        for label, plan in [("updated", updated), ("locked", locked)]:
            full = stats(m, simulate(m, plan, 2021))
            row[label] = full[0]
            row[label+"_dd"] = full[1]
            row[label+"_late"] = stats(m, simulate(m, plan, 2024))[0]
            row[label+"_adverse"] = stats(m, simulate(m, plan, 2021, scenario="adverse"))[0]
        rows.append(row)
    frame = pd.DataFrame(rows)
    frame.to_csv(dest/"full.csv", index=False)
    print(frame.groupby("count").median(numeric_only=True).to_string())


if __name__ == "__main__":
    run()
