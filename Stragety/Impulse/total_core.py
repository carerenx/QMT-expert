"""Offline ETF account with cash receivables and split events."""
from pathlib import Path
import numpy as np
import pandas as pd
from core import CAPITAL, CODES, ROOT, fetch, metrics

POOL = CODES + ["159845", "510210"]
FIELDS = ["open", "high", "low", "close", "volume", "turnover"]


class Market:
    def __init__(self):
        calendar = fetch("cal.pq", "viewer/market_calendar.parquet")[0]
        days = pd.DatetimeIndex(pd.to_datetime(calendar.loc[calendar.is_trading_day, "date"]))
        self.days = days = days[(days >= "2015-07-01") & (days <= "2026-08-20")]
        if len(days) != 2708 or not days.is_unique or not days.is_monotonic_increasing:
            raise ValueError("calendar")
        shape = (len(days), len(POOL))
        self.bars = np.full((len(days), 241, len(POOL), 6), np.nan)
        self.div = np.zeros(shape)
        self.pay = np.zeros(shape, dtype=int)
        self.split = np.ones(shape)
        actions = pd.read_csv(Path(__file__).with_name("actions.tsv"), sep="\t", dtype={"code": str})
        for event in actions.itertuples():
            j = POOL.index(event.code)
            i = days.get_loc(event.date)
            if event.cash:
                self.div[i, j] = event.cash
                self.pay[i, j] = days.get_loc(event.payment)
            else:
                self.split[i+1, j] = event.split
        audit = []
        minutes = np.r_[570:691, 781:901]
        for j, code in enumerate(POOL):
            exchange = "SZ" if code.startswith("1") else "SH"
            raw = fetch(code+".parquet", f"data/etf_1m/{exchange}/{code}.parquet")[0]
            first = {"588000": "2020-11-16", "159845": "2021-03-31",
                     "510210": "2021-02-01"}.get(code, "2015-07-01")
            d = raw.set_index("timestamp").loc[first:"2026-08-20"]
            start = days.get_loc(first)
            grid = days[start:].repeat(241) + pd.to_timedelta(np.tile(minutes, len(days)-start), unit="m")
            a = d[FIELDS].to_numpy()
            if (not grid.equals(d.index) or not d.symbol.eq(code).all() or not d.exchange.eq(exchange).all()
                    or not np.isfinite(a).all() or a[:, 2].min() <= 0 or a[:, 4:].min() < 0
                    or (a[:, 1] < np.maximum(a[:, 0], a[:, 3])).any()
                    or (a[:, 2] > np.minimum(a[:, 0], a[:, 3])).any()):
                raise ValueError(code)
            cube = a.reshape(-1, 241, 6)
            self.bars[start:, :, j] = cube
            zero = days[start:][cube[:, :, 4].sum(axis=1) == 0]
            if len(zero) and not (code == "159915" and list(zero) == [pd.Timestamp("2021-02-08")]):
                raise ValueError((code, zero))
            check = ROOT / ("ref"+exchange.lower()+code+".json")
            overlap = 0
            if check.exists():
                ref = pd.read_json(check).set_index("day").close
                ref.index = pd.to_datetime(ref.index)
                ref = ref.reindex(days[start:]).dropna()
                overlap = len(ref)
                np.testing.assert_allclose(ref, self.bars[days.get_indexer(ref.index), -1, j, 3], atol=1e-7)
            audit.append(dict(code=code, first=first, last=days[-1], rows=len(a), zero_days=len(zero),
                              zero_minutes=int((a[:, 4] == 0).sum()), matching_daily=overlap))
        self.close = self.bars[:, -1, :, 3]
        self.reference = np.full(shape, np.nan)
        self.reference[1:] = (self.close[:-1] - self.div[1:]) / self.split[1:]
        ratio = self.close / self.reference
        if np.nanmax(abs(ratio-1)) > .202:
            raise ValueError("unexplained jump")
        self.adjusted = pd.DataFrame(ratio).fillna(1).cumprod().where(np.isfinite(self.close))
        amount = pd.DataFrame(self.bars[:, :, :, 5].sum(axis=1))
        self.eligible = (amount.shift().rolling(20).median().ge(1e8) & amount.shift(60).notna()).to_numpy()
        self.audit = pd.DataFrame(audit)
        self.start = days.searchsorted("2016")
        self.cut = days.searchsorted("2021")

    def rank(self, original=False):
        previous = self.adjusted.shift()
        volatility = np.log(previous).diff().rolling(14).std()
        scores = (volatility * (previous.shift(24) / previous)**4).to_numpy().copy()
        if original:
            scores[:, 5:] = -1
        else:
            scores[~self.eligible] = -1
        scores[~np.isfinite(scores)] = -1
        top = scores.argmax(axis=1)
        choices = np.empty((len(top), len(POOL)+1), dtype=int)
        best = scores[np.arange(len(top)), top]
        for j in range(len(POOL)):
            choices[:, j] = np.where(best > scores[:, j]*1.6, top, j)
        choices[:, -1] = top
        choices[best < 0] = -1
        return choices

    def replay(self, policy, start, stop, cost=1, delay=0, detail=False, prior=False, capital=CAPITAL):
        cash = capital
        due = np.zeros(len(self.days))
        pending = 0.
        held = -1
        qty = 0
        traded = 0.
        count = 0
        rejected = 0
        secondary = False
        hybrid = policy.shape[1] == 2*len(POOL)+3
        nav = []
        fills = []
        for i in range(start, stop):
            cash += due[i]
            pending -= due[i]
            if held >= 0:
                qty = int(qty * self.split[i, held] + 1e-8)
                if self.div[i, held]:
                    payment = qty * self.div[i, held]
                    pending += payment
                    due[self.pay[i, held]] += payment
            target = policy[i, held if held >= 0 else len(POOL)]
            minute = policy[i, -1]
            if hybrid:
                primary_entry = policy[i, len(POOL)]
                use_backup = (held < 0 or secondary) and primary_entry < 0
                if use_backup:
                    target = policy[i, len(POOL)+1+(held if held >= 0 else len(POOL))]
                if primary_entry >= 0:
                    secondary = False
            if held != target:
                for side in (-1, 1):
                    if side == -1 and held < 0:
                        continue
                    if side == 1 and target < 0:
                        break
                    j = held if side < 0 else target
                    lag = int(delay[i]) if isinstance(delay, np.ndarray) else delay
                    t = minute + lag + (2 if side < 0 else 3)
                    bar = self.bars[i, t, j]
                    price = bar[0]
                    budget = min(cash / (1 + .0008*cost), (cash - 5*cost)/(1+.0005*cost))
                    size = qty if side < 0 else int(budget / price / 100)*100
                    if (size <= 0 or size > bar[4]*.05 or bar[5] <= 0
                            or (prior and size > self.bars[i, minute-1, j, 4]*.05)
                            or abs(price / self.reference[i, j]-1) >= .095):
                        rejected += 1
                        break
                    value = price * size
                    fee = cost * (max(5, .0003 * value) + .0005 * value)
                    cash -= side * value + fee
                    qty += side * size
                    held = j if qty else -1
                    if cash < -1e-6 or qty < 0:
                        raise ArithmeticError("account")
                    if hybrid and side > 0:
                        secondary = use_backup
                    count += 1
                    traded += value
                    if detail:
                        fills.append([self.days[i], minute, t, POOL[j], side*size, price, fee, cash])
            nav.append(cash + pending + (qty * self.close[i, held] if held >= 0 else 0))
        curve = np.array(nav)
        summary = metrics(self.days, start, curve * (CAPITAL / capital))
        summary.update(orders=count, rejected=rejected, turnover=traded/curve.mean())
        return summary, curve, fills

    def report(self, folder, label, policy, start, cost=1, delay=0, prior=False):
        summary, nav, fills = self.replay(policy, start, len(self.days), cost, delay, True, prior)
        frame = pd.DataFrame(fills, columns="date signal_index fill_index code qty price cost cash".split())
        frame.to_csv(folder / (label+".csv"), index=False)
        equity = pd.Series(nav, index=self.days[start:], name="nav")
        equity.to_csv(folder / (label+"_nav.csv"))
        annual = equity.groupby(equity.index.year).last()
        summary.update((annual / annual.shift(fill_value=CAPITAL) - 1).to_dict())
        return {"case": label, **summary}


def research(build, grid, out):
    m = Market()
    m.audit.to_csv(out / "audit.csv", index=False)
    print(m.audit.to_string(index=False), flush=True)
    make = build(m)
    rows = []
    rolling = np.zeros((len(m.days), len(POOL)+2), dtype=int)
    for year in [2021, 2022, 2023, 2024, 2025, 2026, 2027]:
        stop = m.days.searchsorted(str(year))
        stats = []
        for p in grid:
            result = m.replay(make(p), m.start, stop)[0]
            stats.append(dict(params=p, **result))
        ranked = pd.DataFrame(stats).sort_values("cagr", ascending=False, kind="stable")
        ranked.to_csv(out / f"train_{year}.csv", index=False)
        pick = ranked.iloc[0].params
        print(year, ranked.iloc[0].to_dict(), flush=True)
        if year == 2021:
            frozen = make(pick)
        rolling[stop:] = make(pick)[stop:]
    base = np.full_like(frozen, 0)
    base[:, -1] = 30
    policies = {"510300": base, "original": np.column_stack((m.rank(True), base[:, -1])),
                "expanded": np.column_stack((m.rank(), base[:, -1])), "frozen": frozen}
    for name, action in policies.items():
        rows.append(m.report(out, name+"_long", action, m.start))
    rows.append(m.report(out, "explore_long", make(pick), m.start))
    policies["rolling"] = rolling
    recent = m.days.searchsorted("2024")
    for name, action in policies.items():
        rows.append(m.report(out, name+"_recent", action, recent))
    for name, action in policies.items():
        rows.append(m.report(out, name, action, m.cut))
        if name in ("rolling", "frozen", "expanded"):
            rows.append(m.report(out, name+"_double", action, m.cut, cost=2))
            rows.append(m.report(out, name+"_late", action, m.cut, delay=5))
            rows.append(m.report(out, name+"_prior", action, m.cut, prior=True))
    for name in ("frozen", "expanded", "rolling"):
        action = policies[name]
        for value, options in [("double", dict(cost=2)), ("late", dict(delay=5)), ("prior", dict(prior=True))]:
            rows.append(m.report(out, name+"_recent_"+value, action, recent, **options))
            if name != "rolling":
                rows.append(m.report(out, name+"_long_"+value, action, m.start, **options))
    report = pd.DataFrame(rows).set_index("case")
    report.to_csv(out / "results.csv")
    print(report.iloc[:, :6].round(4).to_string())



def breadth_model(market):
    choices = market.rank()
    cache = {}

    def policy(p):
        minute, lookback, weight, entry, exit_level = p
        key = p[:3]
        if key not in cache:
            price = market.bars[:, minute, :, 3]
            earlier = market.adjusted.shift(lookback).to_numpy()
            trend = market.adjusted.shift().to_numpy() / earlier * (price / market.reference) - 1
            impulse = price / market.bars[:, 1, :, 0] - 1
            data = np.where(market.eligible, trend + weight * impulse, np.nan)
            cache[key] = pd.DataFrame(data).median(axis=1).to_numpy()
        breadth = cache[key]
        action = choices.copy()
        action[breadth <= entry] = np.r_[np.arange(len(POOL)), -1]
        action[(breadth <= exit_level) | ~np.isfinite(breadth)] = -1
        return np.column_stack((action, np.full(len(action), minute)))
    return policy
