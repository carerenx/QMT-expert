import hashlib

import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2] / "output" / "impulse"
ROOT.mkdir(exist_ok=True, parents=True)
URL = "https://hf-mirror.com/datasets/neigezhu/china-etf-1min-ohlcv/resolve/main/"
CODES = ["510300", "510050", "510500", "159915", "588000"]
CAPITAL = 100000
def fetch(key, remote):
    path = ROOT / key
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "120",
                        URL + remote, "-o", str(tmp)], check=True)
        tmp.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    pinned = pd.read_csv(Path(__file__).with_name("snapshot.txt"), dtype=str).set_index("code")
    code = "calendar" if key == "cal.pq" else path.stem
    if digest != pinned.loc[code, "sha256"]:
        raise ValueError("snapshot changed: " + key)
    return pd.read_parquet(path), digest


def load():
    cal, digest = fetch("cal.pq", "viewer/market_calendar.parquet")
    days = pd.DatetimeIndex(pd.to_datetime(cal.loc[cal.is_trading_day, "date"]))
    days = days[(days >= "2021") & (days <= "2026-08-20")]
    minutes = np.r_[570:691, 781:901]
    expected = pd.DatetimeIndex(days.repeat(241) + pd.to_timedelta(np.tile(minutes, len(days)), unit="m"))
    if len(days) != 1365 or not expected.is_unique or not expected.is_monotonic_increasing:
        raise ValueError("calendar changed")
    audit = [dict(code="calendar", sha256=digest)]
    arrays = []
    for code in CODES:
        market = "SZ" if code.startswith("1") else "SH"
        name = code + ".parquet"
        raw, digest = fetch(name, f"data/etf_1m/{market}/{name}")
        d = raw.set_index("timestamp").loc["2021":"2026-08-20"]
        if not d.index.equals(expected) or not d.symbol.eq(code).all() or not d.exchange.eq(market).all():
            raise ValueError(code + " minute grid or instrument")
        a = d[["open", "high", "low", "close", "volume", "turnover"]].to_numpy()
        if (not np.isfinite(a).all() or a[:, 2].min() <= 0 or a[:, 4:].min() < 0
                or (d.high < np.maximum(d.open, d.close)).any()
                or (d.low > np.minimum(d.open, d.close)).any()):
            raise ValueError(code + " invalid bar")
        arrays.append(a.reshape(-1, 241, 6))
        audit.append(dict(code=code, sha256=digest, rows=len(d), start=d.index.min(),
                          end=d.index.max(), zero_volume=int((d.volume == 0).sum())))
    pd.DataFrame(audit).to_csv(ROOT / "audit.csv", index=False)
    return days, np.stack(arrays, axis=2)


def signals(bars, params):
    minute, lookback, weight, floor, band = params
    price = bars[:, minute, :, 3]
    score = np.zeros_like(price)
    score[lookback:] = price[lookback:] / bars[:-lookback, -1, :, 3] - 1
    score += weight * (price / bars[:, 1, :, 0] - 1)
    return score, score.argmax(axis=1)


def simulate(bars, schedule, start, end, cost=1, delay=0, fixed=None, detail=False, trail=False, vol=False, relative=False, regime=False, strength=False, prior=False):
    cash = CAPITAL
    pos = -1
    shares = 0
    nav = []
    fills = []
    traded = 0
    rejected = 0
    count = 0
    peak = 0.0
    last = None
    for i in range(start, end):
        params = schedule[i]
        minute, _, _, floor, band = params[:5]
        if fixed is not None:
            minute = 30
            target = fixed
        else:
            if last != params:
                if relative:
                    close = pd.DataFrame(bars[:, -1, :, 3]).shift()
                    score = np.log(close).diff().rolling(params[2]-1).std().to_numpy()
                    if strength:
                        ratio = close / close.shift(params[1])
                        score = score * ratio.to_numpy() ** params[5]
                    leaders = score.argmax(axis=1)
                    if regime:
                        index = bars[:, minute, 0, 3]
                        trend = index / close[0].rolling(params[1]).mean().to_numpy() - 1
                elif vol:
                    close = pd.DataFrame(bars[:, -1, :, 3]).shift()
                    score = bars[:, minute, :, 3] / close.rolling(params[1]).mean().to_numpy() - 1
                    sigma = np.log(close).diff().rolling(params[2]-1).std().to_numpy()
                    leaders = np.where(score > floor, sigma, -1).argmax(axis=1)
                else:
                    score, leaders = signals(bars, params)
                last = params
            target = leaders[i]
            top = score[i, target]
            if relative:
                if pos >= 0 and top <= score[i, pos] * (1 + band):
                    target = pos
                if regime:
                    if trend[i] <= (floor if pos < 0 else params[5]):
                        target = -1
                    elif pos >= 0 and trend[i] <= floor:
                        target = pos
            elif vol and pos >= 0:
                target = pos if score[i, pos] > band else -1
            elif trail and pos >= 0:
                mark = bars[i, minute, pos, 3]
                peak = max(peak, mark)
                target = -1 if mark <= peak * (1 - band) else pos
            elif top <= floor:
                target = -1
            elif pos >= 0 and score[i, pos] > floor and top - score[i, pos] <= band:
                target = pos
        for side in (-1, 1):
            if pos == target or (side < 0 and pos < 0) or (side > 0 and (pos >= 0 or target < 0)):
                continue
            j = pos if side < 0 else target
            t = minute + delay + (2 if side < 0 else 3)
            bar = bars[i, t, j]
            ref = bars[i - 1, -1, j, 3]
            px = bar[0]
            # Charge slippage separately, so the quoted opening print stays inside OHLC.
            rate = .0008 * cost
            lots = int(min(cash / (1 + rate), (cash - 5 * cost) / (1 + .0005 * cost)) / px / 100)
            qty = shares if side < 0 else lots * 100
            if (qty <= 0 or (prior and qty > .05 * bars[i, minute-1, j, 4]) or qty > .05 * bar[4] or bar[5] <= 0
                    or abs(px / ref - 1) >= .095):
                rejected += 1
                continue
            value = qty * px
            fee = cost * (max(5, value * .0003) + value * .0005)
            cash -= side * value + fee
            shares += side * qty
            pos = j if shares else -1
            if cash < -1e-6 or shares < 0:
                raise ArithmeticError("account")
            peak = px if shares else 0.0
            count += 1
            if detail:
                fills.append([i, minute, t, CODES[j], side * qty, px, fee, cash])
            traded += value
        nav.append(cash + shares * bars[i, -1, pos, 3])
    return np.array(nav), fills, count, traded, rejected


def metrics(days, start, nav):
    path = np.r_[CAPITAL, nav]
    years = (days[start + len(nav) - 1] - days[start - 1]).days / 365.25
    return dict(cagr=(nav[-1] / CAPITAL) ** (1 / years) - 1,
                drawdown=(path / np.maximum.accumulate(path) - 1).min(),
                total=nav[-1] / CAPITAL - 1)


def run(grid, trail=False, vol=False, relative=False, regime=False, strength=False):
    from functools import partial
    replay = partial(simulate, trail=trail, vol=vol, relative=relative, regime=regime, strength=strength)
    out = ROOT / ("v6" if strength else "v5" if regime else "v4" if relative else "v3" if vol else "v2" if trail else "v1")
    out.mkdir(exist_ok=True)
    days, bars = load()
    start = 60
    split = days.searchsorted("2024")
    rolling = [None] * len(days)
    frozen = None
    for year in (2024, 2025, 2026):
        cut = days.searchsorted(str(year))
        rows = []
        for p in grid:
            nav, _, n, value, skips = replay(bars[:cut], [p] * cut, start, cut)
            rows.append(dict(params=p, orders=n, rejected=skips, **metrics(days, start, nav)))
        ranking = pd.DataFrame(rows).sort_values("cagr", ascending=False, kind="stable")
        ranking.to_csv(out / f"train_{year}.csv", index=False)
        choice = ranking.iloc[0].params
        print(year, ranking.iloc[0].to_dict(), flush=True)
        rolling[cut:] = [choice] * (len(days) - cut)
        if frozen is None:
            frozen = [choice] * len(days)
    results = []
    equity = pd.DataFrame(index=days[split:])
    cases = [(x, frozen, 1, 0, j) for j, x in enumerate(CODES)]
    for name, schedule in [("frozen", frozen), ("rolling", rolling)]:
        cases.extend([(name, schedule, 1, 0, None), (name+"_2x", schedule, 2, 0, None),
                      (name+"_late", schedule, 1, 5, None)])
    cases.append(("prior", rolling, 1, 0, None))
    for label, schedule, cost, delay, fixed in cases:
        nav, fills, count, value, skips = replay(bars, schedule, split, len(days), cost, delay, fixed, True, prior=label == "prior")
        equity[label] = nav
        ledger = pd.DataFrame(fills, columns="date signal_index fill_index code qty price cost cash".split())
        ledger["date"] = days.take(ledger.date.to_numpy(dtype=int))
        ledger.to_csv(out / (label+".csv"), index=False)
        results.append(dict(case=label, **metrics(days, split, nav), orders=count,
                            turnover=value/nav.mean(), rejected=skips))
    equity.to_csv(out / "equity.csv")
    yearly = equity.groupby(equity.index.year).last()
    annual = yearly / yearly.shift(fill_value=CAPITAL) - 1
    report = pd.DataFrame(results).set_index("case").join(annual.T)
    report.to_csv(out / "result.csv")
    print(report.round(4).to_string())



    full = []
    for p in grid:
        nav, _, n, value, skips = replay(bars, [p] * len(days), start, len(days))
        full.append(dict(params=p, orders=n, rejected=skips, turnover=value/nav.mean(),
                         **metrics(days, start, nav)))
    frontier = pd.DataFrame(full).sort_values("cagr", ascending=False, kind="stable")
    frontier.to_csv(out / "explore.csv", index=False)
    winner = frontier.iloc[0].params
    near = frontier[frontier.params.map(lambda p: sum(a != b for a, b in zip(p, winner)) == 1)]
    print("exploratory only", winner, "neighbor median", near.cagr.median(), days[start])
    curve = pd.DataFrame(index=days[start:])
    for name, cost, delay in [("peak", 1, 0), ("double", 2, 0), ("delay", 1, 5)]:
        nav, fills, n, value, skips = replay(bars, [winner] * len(days), start, len(days),
                                             cost, delay, detail=True)
        curve[name] = nav
        print(name, metrics(days, start, nav), n, value/nav.mean(), skips)
        ledger = pd.DataFrame(fills, columns="date signal_index fill_index code qty price cost cash".split())
        ledger["date"] = days.take(ledger.date.to_numpy(dtype=int))
        ledger.to_csv(out / (name+".csv"), index=False)
    curve.to_csv(out / "explore_nav.csv")
    annual = curve.groupby(curve.index.year).last()
    print((annual / annual.shift(fill_value=CAPITAL) - 1).round(4))
