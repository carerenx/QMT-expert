# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_native302.py。V302.md。临时目录运行单文件模拟，重载与跨日复读。
# 原105、510300已核验一分钟缓存。只测等待期，逐项核对连续模拟，不读取任何实际账户或委托。
import csv
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from check_native291 import Terminal as QuoteFixture, markets, read
from check_mixed301 import verify
from check_prior290 import independent
from main_data import ROOT
from paper_clock289 import inspect

BASE = Path(__file__).resolve().parent
OUT = ROOT/"v302"
SOURCE = BASE.parent/"MyPy-Q"/"QMT_宽基脉冲_v302_逐日计时模拟.py"
DIGEST = "3009f2665431c0551dec692c94877961a82a77794c43bde2c1ec59fe285a09cb"
CASES = ("20220208", "20230109", "20240208", "20240219")


def model():
    if sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != DIGEST:
        raise ValueError("V302 changed")
    spec = importlib.util.spec_from_file_location("paper302", SOURCE)
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    assert q.NAME == "Impulse302" and q.MODE == "PAPER" and q.INITIAL_CASH == 50000
    return q


class Terminal(QuoteFixture):
    keep = None

    def attach(self):
        fresh = model()
        fresh.os = self.fs
        fresh.ACTIONS = self.q.ACTIONS.copy()
        fresh._log = lambda message: None
        fresh.observed_at = lambda: self.now
        self.q = fresh
        self.model = fresh
        self.q.init(self)

    def get_market_data_ex(self, *args, **kwargs):
        result = super().get_market_data_ex(*args, **kwargs)
        if self.keep is not None and kwargs["period"] == "1m" and not kwargs["subscribe"]:
            frame = result["510300.SH"]
            result["510300.SH"] = frame[frame.index.str[:8].isin(self.keep)]
        return result


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def replay(m, tape, case, kind):
    start = case["start"]
    baseline = kind == "original"
    end = "20260728" if baseline else case["daily_first"]
    keep = None
    if not baseline:
        keep = case["dates"].split() if kind == "related" else []
    path = OUT/(start+"_"+kind+".zip")
    with TemporaryDirectory() as tmp, ZipFile(ROOT/"v289"/"historical_only.zip") as ref, \
            ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=1) as target:
        desk = Terminal(m, tape, tmp)
        desk.keep = keep
        fingerprints = []
        calls = []
        total = 0
        fills = 0
        first = ""
        for i in range(desk.dates.index(start), desk.dates.index(end)+1):
            s = desk.session(i)
            day = s["day"]
            calls.append(desk.reads)
            clock = s["clock"]
            origin = clock["origin"]
            assert clock["revision"] is None and "Impulse302" in desk.ledger.parts
            if day == start:
                assert origin["needed"] == case["dates"].split()
                assert origin["used"] == ([] if kind == "daily" else origin["needed"])
                assert " ".join(map(str, origin["initial"])) == case["daily_states" if kind == "daily" else "full_states"]
                if not baseline:
                    page = desk.html.read_text(encoding="utf8")
                    assert "首日相关日期" in page and "已核十点 "+str(len(origin["used"]))+" 天" in page
                    page = page.replace("<main>", "<main><aside>历史模拟演示，非实收信号，未接入交易账户</aside>")
                    (OUT/(start+"_"+kind+".html")).write_text(page, encoding="utf8")
            if clock["qualified"] and not first:
                first = day
            assert (clock["first"] or "") == first
            unclocked = {k: v for k, v in s.items() if k != "clock"}
            if baseline:
                assert unclocked == json.loads(ref.read(day+".json")), day
            fingerprints.append(sha256(json.dumps(unclocked, sort_keys=True).encode()).digest())
            total += len(s["orders"])
            fills += sum(len(o["deals"]) for o in s["orders"].values())
            target.writestr(desk.ledger.name, desk.ledger.read_bytes())
            if len(fingerprints) % 250 == 0:
                print("continuous", day, len(fingerprints), flush=True)
        assert len(desk.lookups) == 1
        assert first == case["daily_first" if kind == "daily" else "full_first"]
        if baseline:
            assert calls == [int(r["reads"]) for r in read("V291_sessions.csv") if r["phase"] == "original"]
        row = dict(start=start, kind=kind, end=end, days=len(fingerprints), status=origin["source"],
                   needed=" ".join(origin["needed"]), used=" ".join(origin["used"]), first=first,
                   orders=total, fills=fills, cash=round(s["cash"], 6), reloads=desk.reloads,
                   lookups=len(desk.lookups), reads=sum(calls), ledger=sha256(b"".join(fingerprints)).hexdigest())
        print(start, kind, first, total, fills, row["cash"], flush=True)
        return row


def starts(m, tape, cases):
    # Cut individual whole sessions from the rows actually parsed by the new script.
    with TemporaryDirectory() as tmp, ZipFile(ROOT/"v289"/"historical_only.zip") as z:
        desk = Terminal(m, tape, tmp)
        q = desk.q
        names = sorted(z.namelist())
        timeline = list(inspect((p, z.read(p)) for p in names))
        previous = read("V290_starts.csv")
        assert len(cases) == len(timeline) == len(previous) == 1105
        counts = {}
        for k, case in enumerate(cases):
            day = case["start"]
            i = desk.dates.index(day)
            state = json.loads(z.read(day+".json"))
            prices = state["prior"]["510300"]
            dates = state["dates"]
            recent = dates[-11:]
            frame = desk.fund.loc[recent[0]+"093000":recent[-1]+"150000"]
            info = q.reduce_prior(frame, recent)
            assert info["status"] == "ok"
            rows = info["rows"]
            bounds = q.daily_bounds(desk.daily_frames["510300"].iloc[i-11:i])
            lows = [(d, b[0], b[1]) for d, b in zip(recent, bounds, strict=True)]
            ticks = [(r["day"], r["ten"], r["ten"]) for r in rows]
            expected = verify(timeline, k, previous[k], prices, lows, ticks)
            assert {key: str(v) for key, v in expected[0].items()} == case
            keep = set(case["dates"].split())
            missing = [dict(day=d, count=0, grid=False, ten_volume=None, ten=None,
                            low=None, high=None, close=None) for d in recent]

            def test(group, name):
                partial = [r if r["day"] in group else blank for r, blank in zip(rows, missing, strict=True)]
                status = "ok" if len(group) == 11 else "missing"
                result = q.clock_seed(dates, prices, bounds, dict(status=status, rows=partial))
                assert result[3] == sorted(keep) and result[4] == sorted(keep & group)
                counts[name] = counts.get(name, 0)+1
                return " ".join(map(str, result[1]))

            for name, group in (("daily", set()), ("last", set(recent[-1:])), ("two", set(recent[-2:])),
                                ("relevant", keep), ("full", set(recent))):
                assert test(group, name) == case[name+"_states"]
            for j, d in enumerate(recent):
                result = test(set(recent)-{d}, "missing")
                # Independent update by last possible signal date, for this particular omitted day.
                trial = list(ticks)
                trial[j] = lows[j]
                assert independent(dates, prices, trial) == set(map(int, result.split()))
                assert (result != case["full_states"]) == (d in case["changed_without"].split())
        return counts


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    material = markets()
    cases = read("V301_starts.csv")
    OUT.mkdir(exist_ok=True)
    row = replay(*material, cases[0], "original")
    assert (row["orders"], row["fills"], row["reloads"], row["days"]) == (551, 560, 149, 1105)
    results = [row]
    for day in CASES:
        case = next(r for r in cases if r["start"] == day)
        daily = replay(*material, case, "daily")
        exact = replay(*material, case, "related")
        assert exact["ledger"] == daily["ledger"] and daily["reads"] == exact["reads"]
        results.extend((daily, exact))
    save("sessions", results)
    counts = starts(*material, cases)
    save("seeds", [counts])
    print(counts)


if __name__ == "__main__":
    run()
