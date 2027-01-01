# -*- coding: utf-8 -*-
# python Stragety/Impulse/starts329.py  本地核对V312首轮启动。先核验late329.py，见V329.md。
# 每个完整首日从空仓独立启动，价格条件与计时分开，原12日急跌和3日急涨均保留。
import csv

from daily321 import HERE
from daily321 import save
from gap320 import native
from late329 import OUT
from late329 import load
from paired_pool307 import rank
from pulse326 import HOLD


def raw_signal(m, i, q):
    assert i >= m.start and m.available[i].all()
    past = {}
    quotes = {}
    for j, c in enumerate(m.codes):
        past[c] = [[float(m.close[k, j]), float(m.reference[k, j]), float(m.amount.iat[k, j])]
                   for k in range(i-20, i)]
        ten = m.bars[i, 30, j]
        quotes[c] = dict(close=float(ten[3]), ref=float(m.reference[i, j]), volume=float(ten[4]))
    days = m.days.strftime("%Y%m%d").tolist()
    result = q.new_day(None, days[i], days[i-20:i], past, quotes, {})
    if result["mode"] != "cash":
        ranked = rank(m, i)
        assert result["mode"] == ranked[0] and result["targets"] == ranked[1][:5]
    prior = []
    bounds = []
    for j in range(i-11, i):
        grid = m.bars[j, :, 0]
        assert m.available[j, 0] and grid[30, 4] > 0
        prior.append(dict(day=days[j], low=float(min(grid[:, 2])), high=float(max(grid[:, 1])),
                          close=float(grid[-1, 3]), ten=float(grid[30, 3]), ten_volume=float(grid[30, 4]), grid=True))
        bounds.append((float(m.ohlc[j, 0, 2]), float(m.ohlc[j, 0, 1])))
    seed = q.clock_seed(days[i-20:i], past["510300"], bounds, dict(status="ok", rows=prior))
    assert seed[0] == "ten" and seed[2] == "ok"
    return dict(day=days[i], mode=result["mode"], eligible=result["eligible"], names=" ".join(result["targets"]),
                move10=round(result["long_move"]*100, 8), move3=round(result["short_move"]*100, 8),
                seed=" ".join(map(str, seed[1])), anchor=quotes["510300"]["close"])


def clock_cases(signals):
    q = native()
    for start, first in enumerate(signals):
        values = list(map(int, first["seed"].split()))
        latest = None
        missed = []
        mode = ""
        names = ""
        for k in range(start, len(signals)):
            r = signals[k]
            step = r["mode"]
            ready = values == [0]
            if step != "cash" and ready:
                latest = k
                names = r["names"]
                mode = step
                break
            if step != "cash":
                missed.append(r["day"])
            next_values = q.shift_clock(values, step)
            assert next_values == sorted({v-1 if v else HOLD.get(step, 1)-1 for v in values})
            values = next_values
        expiry = ""
        day = ""
        if latest is not None:
            day = signals[latest]["day"]
            due = latest+HOLD[mode]
            if due < len(signals):
                expiry = signals[due]["day"]
            status = "entered" if expiry else "pending"
        else:
            status = "blocked_by_clock" if missed else "no_trigger"
        yield dict(start=first["day"], seed=first["seed"], first=day, mode=mode, names=names, expiry=expiry,
                   skipped=" ".join(missed), status=status)


def exact_etf(m):
    # The fund has no ex-date in this interval. No stock signal is inferred from missing bars.
    with (HERE/"V326_directions.csv").open(encoding="utf8") as stream:
        prior = {r["day"]: r for r in csv.DictReader(stream)}
    for i, day in enumerate(m.days.strftime("%Y-%m-%d")):
        if not m.available[i, 0]:
            continue
        old = prior[day]
        ten = float(m.bars[i, 30, 0, 3])
        assert m.bars[i, 30, 0, 4] > 0
        a = int(old["long_ref"])/1000
        b = int(old["short_ref"])/1000
        if i >= 10:
            assert a == m.close[i-10, 0] and b == m.close[i-3, 0]
        assert int(old["low"]) <= round(ten*1000) <= int(old["high"])
        mode = "dip" if ten/a-1 < -.04 else "jump" if ten/b-1 > .025 else "cash"
        yield dict(day=day, price=ten, change_ticks=round(ten*1000)-int(old["ten"]),
                   mode=mode, nominal=old["nominal"], in_band=int(mode in old["band"].split()),
                   complete=int(m.available[i].all()))


def compute(m):
    q = native()
    results = [raw_signal(m, i, q) for i in range(m.start, len(m.days))]
    starts = list(clock_cases(results))
    etf = list(exact_etf(m))
    prices = {r["day"].replace("-", ""): r["mode"] for r in etf}
    assert all(prices[r["day"]] == r["mode"] and r["eligible"] >= 5 for r in results)
    with (HERE/"V328_pools.csv").open(encoding="utf8") as stream:
        limits = {r["day"].replace("-", ""): r for r in csv.DictReader(stream) if r["skip"] == "0"}
    for signal in results:
        day = signal["day"]
        if day in limits and limits[day]["mode"] == signal["mode"]:
            assert set(signal["names"].split()) <= set(limits[day]["possible"].split())
            if limits[day]["n"] == "1":
                assert signal["names"] == limits[day]["must"]
    return results, starts, etf


if __name__ == "__main__":
    data = load()[0]
    outputs = compute(data)
    for name, table in zip(["signals", "starts", "etf"], outputs, strict=True):
        save(name, table, OUT)
    print([row for row in outputs[0] if row["mode"] != "cash"])
    print("confirmed starts", [s["start"] for s in outputs[1] if s["first"]])
