# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_native291.py。见V291.md。独立临时目录，实写日期文件，三次模拟冷启动。
# 先运行check_clock289.py生成连续对照账本。只使用已核验分钟缓存，不连接行情或账户。
import csv
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import pandas as pd

from check_disk288 import Disk
from check_paper288 import Market
from check_timer280 import FIELDS, TimerCounter, filesystem
import main_data as data
from paper_clock289 import inspect
from prior_clock290 import progress, starting_states
from selection_core import assemble_pool, calendar, market_cache


BASE = Path(__file__).resolve().parent
OUT = data.ROOT/"v291"
SOURCE = BASE.parent/"MyPy-Q"/"QMT_宽基脉冲_v291_起始计时模拟.py"
DIGEST = "2ade499e1faf8a146367fd9cd2683a1a136e83824ce43b763aa35b23f43bf75a"


def model():
    raw = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != DIGEST:
        raise RuntimeError("V291 changed")
    spec = importlib.util.spec_from_file_location("native291", SOURCE)
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    assert q.NAME == "Impulse291" and q.MODE == "PAPER" and q.INITIAL_CASH == 50000
    return q


def markets():
    OUT.mkdir(parents=True, exist_ok=True)
    codes = model().STOCKS
    cached = market_cache(codes, OUT)
    days = cached[1]
    assert len(cached[0]) == 106 and len(days) == 1437
    assert str(days[0].date()) == "2020-09-01" and str(days[-1].date()) == "2026-08-06"
    raw = pd.read_parquet(data.ROOT/"v64/data/510300.pq", filters=[
        ("timestamp", ">=", days[0]), ("timestamp", "<", days[-1]+pd.Timedelta(days=1))]).set_index("timestamp")
    tape = data.check(raw, "510300", data.times(calendar())[-241*len(days):])
    assert (tape[:, :115] == cached[0]["510300"]["bars"]).all()
    assert (tape[:, -1, 3] == cached[0]["510300"]["close"]).all()
    print("Verified", len(cached[0]), len(days), days[0], days[-1], flush=True)
    return assemble_pool("original", codes, cached[0], days), tape


def fund_frame(m, tape):
    labels = m.days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691, 781:901], len(m.days)), unit="m")
    return pd.DataFrame(tape.reshape(-1, 6), index=labels.strftime("%Y%m%d%H%M%S"), columns=FIELDS)


def read(name):
    with (BASE/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (OUT/(name+".csv")).open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class Terminal(Disk):
    get_full_tick = Market.get_full_tick

    def __init__(self, m, tape, root):
        Market.__init__(self, m, model())
        self.fs = filesystem(root)
        self.calendar = self.dates
        self.indices = self.idx
        self.daily_frames = {
            c: pd.DataFrame(dict(close=m.close[:, j], preClose=m.reference[:, j],
                                 amount=m.amount.iloc[:, j].to_numpy()), index=self.calendar)
            for j, c in enumerate(m.codes)}
        self.daily_frames["510300"]["high"] = tape[:, :, 1].max(axis=1)
        self.daily_frames["510300"]["low"] = tape[:, :, 2].min(axis=1)
        self.fund = fund_frame(m, tape)
        self.reloads = 0
        self.lookups = []
        self.attach()

    def attach(self):
        fresh = model()
        fresh.os = self.fs
        fresh.ACTIONS = self.q.ACTIONS.copy()
        fresh._log = lambda message: None
        fresh.observed_at = lambda: self.now
        self.q = fresh
        self.model = fresh
        self.q.init(self)

    def get_market_data_ex(self, fields, symbols, period, start_time, end_time, count, dividend_type,
                           fill_data, subscribe):
        if period == "1m" and not subscribe:
            self.lookups.append((self.today, self.t, start_time, end_time))
            assert self.t == 6 and symbols == ["510300.SH"] and self.warmed
            assert fields == [] and count == -1 and dividend_type == "none" and not fill_data
            assert start_time == self.dates[self.i-11]+"093000"
            assert end_time == self.dates[self.i-1]+"150000"
            return {"510300.SH": self.fund.loc[start_time:end_time]}
        if period == "1m" and subscribe and self.t in (31, 33) and start_time == self.today+"093000":
            assert end_time == self.q.stamp(self.today, self.t-1)
            assert fields == [] and count == -1 and dividend_type == "none" and not fill_data
            assert symbols == [self.q.symbol(c) for c in self.q.CODES]
            self.warmed = True
            self.reads += 1
            labels = [self.q.stamp(self.today, t) for t in range(self.t)]
            return {s: pd.DataFrame(self.m.bars[self.i, :self.t, self.indices[s[:6]]],
                                    index=labels, columns=FIELDS) for s in symbols}
        return TimerCounter.get_market_data_ex(self, fields, symbols, period, start_time, end_time,
                                                count, dividend_type, fill_data, subscribe)


def independent(folder, records):
    days = sorted(folder.glob("*.json"))
    assert len(days) == len(records)
    reference = list(inspect((p.name, p.read_bytes()) for p in days))
    one = json.loads(days[0].read_bytes())
    origin = one["clock"]["origin"]
    assert origin["source"] == "ten" and origin["reason"] == "ok"
    prices = [(r["day"], r["ten"], r["ten"]) for r in origin["minute"]["rows"]]
    possible = starting_states(one["dates"], one["prior"]["510300"], "ten", prices)
    assert origin["initial"] == sorted(possible)
    first = None
    for rec, plain, assisted in zip(records, reference, progress(reference, possible), strict=True):
        c = rec["clock"]
        assert not c["revision"] and c["origin"] == origin
        assert plain["before"] == c["plain_before"] and plain["after"] == c["plain_after"]
        assert c["plain"] == plain["certain"] and c["fresh"] == plain["fresh"]
        assert c["potential"] == plain["potential"]
        assert c["before"] == assisted["before"] and c["after"] == assisted["after"]
        assert assisted["common_if_verified"] == c["qualified"] == c["conditional"]
        if c["qualified"] and not first:
            first = rec["day"]
        assert c["first"] == first


def replay(m, tape, start, baseline):
    case = next(r for r in read("V290_starts.csv") if r["start"] == start)
    until = "20260728" if baseline else case["none_first"]
    log = []
    with TemporaryDirectory() as root, ZipFile(data.ROOT/"v289"/"historical_only.zip") as archive:
        desk = Terminal(m, tape, root)
        for i in range(desk.dates.index(start), desk.dates.index(until)+1):
            s = desk.session(i)
            c = s["clock"]
            day = s["day"]
            if baseline:
                old = json.loads(archive.read(day+".json"))
                original = {k: v for k, v in s.items() if k != "clock"}
                assert original == old, (day, [k for k in set(original)|set(old) if original.get(k) != old.get(k)])
            log.append(dict(start=start, day=day, phase="original" if baseline else "restart",
                            clock=c, initial=" ".join(map(str, c["origin"]["initial"])),
                            before=" ".join(map(str, c["before"])), after=" ".join(map(str, c["after"])),
                            fresh=int(c["fresh"]), plain=int(c["plain"]), qualified=int(c["qualified"]),
                            first=c["first"] or "", potential=c["potential"], orders=len(s["orders"]),
                            fills=sum(len(o["deals"]) for o in s["orders"].values()), reloads=desk.reloads,
                            reads=desk.reads, cash=round(s["cash"], 6)))
            if not baseline and day == start:
                html = desk.html.read_text(encoding="utf8")
                text = html.replace("<main>", "<main><aside>历史独立模拟，时钟为构造输入，未连接实际账户</aside>")
                (OUT/("demo_"+day+".html")).write_text(text, encoding="utf8")
            if len(log) % 250 == 0 or len(log) == 1:
                print("Verified", start, len(log), day, flush=True)
        assert len(desk.lookups) == 1 and desk.lookups[0][0] == start
        assert log[0]["initial"] == case["ten_states"]
        assert log[-1]["first"] == case["ten_first"]
        assert next(x["day"] for x in log if x["plain"]) == case["none_first"]
        assert next(x["day"] for x in log if x["fresh"]) == case["paper"]
        independent(desk.ledger.parent, log)
        for row in log:
            del row["clock"]
    return log


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    payload = markets()
    records = replay(*payload, "20220104", True)
    old = read("V288_disk.csv")
    assert len(records) == len(old) == 1105
    assert all(x["reads"] == int(r["calls"]) for x, r in zip(records, old, strict=True))
    assert sum(x["orders"] for x in records) == 551 and sum(x["fills"] for x in records) == 560
    assert records[-1]["reloads"] == 149
    for start in ("20230109", "20241022", "20260325"):
        records.extend(replay(*payload, start, False))
    assert len(records) == 1288
    write("sessions", records)
    print("Verified", len(records), "sessions")


if __name__ == "__main__":
    run()
