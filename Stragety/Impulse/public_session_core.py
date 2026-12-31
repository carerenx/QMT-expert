# -*- coding: utf-8 -*-
"""原105股单日公开观察。只从指定入口运行，见 capture300.py、V300.md。"""
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import time
import urllib.request

import archive125 as archive
from capture265 import CLOCK, SIDES, digest, encode, names, order_hint, write
from check_qmt253 import SOURCE, strategy
from counter_quote_core import select, snap
from observation_core import require
from paired_core import parse_pair
from quotes94 import CODES, HERE, sources
import review265
import review271

ROOT = archive.ROOT
NATIVE = "6ec9c49e163b639c0aba8435d6b7af5a0a17ae341d6c165494c18e04f1f60441"
INDEX = {"early": 3, "first": 39, "second": 39}
COUNT = dict(early=106, morning=212, first=20, second=20, close=424)
read = review265.read_json


def checksum(path):
    return digest(path.read_bytes().replace(b"\r\n", b"\n"))


def model():
    require(checksum(SOURCE) == NATIVE, "observation module changed")
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0 and
            q.STOCKS == sorted(CODES[1:]), "wrong mode or pool")
    return q


def requests(stage, plan):
    if stage in INDEX:
        return {c+".json": sources(c)["minute"] for c in names(stage, plan)}
    return archive.jobs(stage)


def check_close(folder, day):
    for code in CODES:
        parse_pair(code, day, read(folder/(code+"_minute.json")), read(folder/(code+"_five.json")))
        symbol = ("sh" if code[0] in "56" else "sz")+code
        daily = read(folder/(code+"_daily.json"))
        require(daily["code"] == 0, "daily error "+code)
        rows = [r for r in daily["data"][symbol]["day"] if r[0] == day]
        other = [r for r in read(folder/(code+"_cross.json")) if r["day"] == day]
        require(len(rows) == len(other) == 1 and all(
            0 < float(rows[0][i]) == float(other[0][key]) < float("inf")
            for i, key in enumerate(("open", "close", "high", "low"), 1)), "daily mismatch "+code)
        require(float(rows[0][5]) > 0 and float(other[0]["volume"]) > 0, "missing volume "+code)


@dataclass(frozen=True)
class DayStudy:
    day: str
    asof: str
    entry: Path
    out: Path
    prior: Path
    plan_hash: str
    queue_hash: str
    branches: Path
    clock_hash: str

    def fingerprint(self):
        files = [self.entry, Path(__file__), SOURCE]
        files += [HERE/n for n in ("original105.csv", "archive125.py", "capture265.py",
                  "review265.py", "review271.py", "counter_quote_core.py", "public_book_core.py",
                  "paired_core.py", "quotes94.py", "check_qmt253.py", "observation_core.py")]
        return digest(encode({f.name: checksum(f) for f in files}))

    def inputs(self):
        raw = (self.prior/"plan.json").read_bytes()
        table = (self.prior/"queue.csv").read_bytes().replace(b"\r\n", b"\n")
        clock = self.branches.read_bytes().replace(b"\r\n", b"\n")
        require(digest(raw) == self.plan_hash and digest(table) == self.queue_hash and
                digest(clock) == self.clock_hash, "frozen inputs changed")
        rows = list(csv.DictReader(StringIO(clock.decode("utf8"))))
        require([int(r["initial"]) for r in rows] == list(range(12)) and
                all(r["after_paired"] == "0" for r in rows), "prior calendar still uncertain")
        plan = json.loads(raw)
        require(plan["day"] == self.day and plan["asof"] == self.asof and self.asof < self.day
                and plan["archive_passed"] is True and plan["orders_allowed"] is False and
                plan["hold_state"] == "unknown" and plan["status"] == "conditional_only", "wrong scope")
        stocks = list(csv.DictReader(StringIO(table.decode("utf8"))))
        refs = {r["code"]: Decimal(r["previous_close"]) for r in stocks}
        require(len(stocks) == len(refs) == 105 and sorted(refs) == sorted(CODES[1:]) and
                all(sorted(plan[s]) == sorted(refs) for s in SIDES), "wrong pool")
        refs["510300"] = Decimal(str(plan["previous_close"]))
        require(all(r.is_finite() and r > 0 for r in refs.values()), "invalid reference")
        return plan, refs

    def window(self, stage):
        hours = CLOCK[stage]
        return (datetime.fromisoformat(self.day+"T"+hours[0]+":03+08:00"),
                datetime.fromisoformat(self.day+"T"+hours[1]+":00+08:00"))

    def inside(self, stage, stamp):
        bounds = self.window(stage)
        return stamp.utcoffset() == timedelta(hours=8) and bounds[0] <= stamp < bounds[1]

    def stopped(self):
        return (self.out/"STOP").exists()

    def claimable(self, stage):
        return not self.stopped() and not any((p/self.day/stage).exists() for p in (archive.OUT, archive.CHAIN))

    def fetch(self, stage, name, url):
        row = dict(name=name, code=name[:6], url=url)
        try:
            start = archive.now()
            require(self.inside(stage, start) and self.claimable(stage), "missed, occupied or stopped")
            row["start"] = start.isoformat()
            with urllib.request.urlopen(url, timeout=8 if stage in INDEX else 10) as response:
                data = response.read()
            end = archive.now()
            row.update(end=end.isoformat(), sha256=digest(data))
            write(self.out/stage/name, data)
            require(start <= end and self.inside(stage, end), "late")
        except Exception as exc:
            row.update(error=type(exc).__name__, failed_at=archive.now().isoformat())
        return row

    def collect(self, stage, plan):
        jobs = requests(stage, plan)
        require(len(jobs) == COUNT[stage], "wrong sample size")
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(lambda name: self.fetch(stage, name, jobs[name]), jobs))
        raw = encode(rows)
        write(self.out/stage/"requests.json", raw)
        write(self.out/stage/"seal.txt", digest(raw).encode())

    def verified(self, stage, plan, start, end):
        path = self.out/stage
        require(self.inside(stage, start) and self.inside(stage, end) and start <= end, "outside window")
        raw = (path/"requests.json").read_bytes()
        seal = digest(raw)
        jobs = requests(stage, plan)
        rows = json.loads(raw)
        require((path/"seal.txt").read_text() == seal and len(rows) == COUNT[stage] and
                [r["name"] for r in rows] == list(jobs), "manifest mismatch")
        values = {}
        for row in rows:
            name = row["name"]
            code = name[:6]
            require("error" not in row and row["url"] == jobs[name] and row["code"] == code,
                    "failed request "+name)
            a = datetime.fromisoformat(row["start"])
            b = datetime.fromisoformat(row["end"])
            require(start <= a <= b <= end and self.inside(stage, a) and self.inside(stage, b), "wrong clock")
            body = (path/name).read_bytes()
            require(digest(body) == row["sha256"], "changed "+name)
            if stage in INDEX:
                values[code] = snap(select(json.loads(body), code, self.day), self.day, INDEX[stage])
        return (values if stage in INDEX else path), dict(count=len(rows), seal=seal)

    def calculate(self, stage, data, accepted, plan, refs):
        if stage == "close":
            check_close(data, self.day)
            return dict(archive_only=True), data
        if stage in ("early", "morning"):
            if stage == "morning":
                paired = review265.morning(plan, data, day=self.day, both=True)
                values = paired[0]
            else:
                values = data
            require(set(values) == set(CODES) and all(v["reference"] == refs[k] for k, v in values.items()),
                    "unexpected reference or missing quote")
            if stage == "early":
                return order_hint(plan, values), values
            result = paired[1]
            mode = result["conditional"]
            candidates = [] if mode == "cash" else result["groups"][mode][:5]
            return dict(result, remaining_before=0, observed_direction=mode, observed_five=candidates), paired
        q = model()
        books = review271.batch(q, plan, stage, data, root=self.out, day=self.day)
        summary = {code: row["status"] for code, row in books["rows"].items()}
        result = dict(book_status=summary, same=sum(v == "ok" for v in summary.values()))
        first = books if stage == "first" else accepted.get("first")
        if first is None:
            return dict(result, reason="missing_first"), books
        comparisons = {}
        if stage == "second":
            result["changes"] = review265.revisions(first["values"], data)
            comparisons = review271.compare(first, books)
            result["comparable"] = sum(v["status"] == "ok" for v in comparisons.values())
        ten = accepted.get("morning")
        if ten is None:
            return dict(result, reason="missing_morning"), books
        for side in SIDES:
            result[side] = review271.scenario(q, side, ten, first, comparisons, day=self.day, details=True)
        mode = ten[1]["conditional"]
        result["observed_side"] = mode if mode in SIDES else None
        return result, books

    def identity(self, stage, stamp, script):
        return dict(day=self.day, stage=stage, started=stamp.isoformat(), program=script,
                    prior=self.plan_hash, queue=self.queue_hash, branches=self.clock_hash,
                    native=NATIVE, orders_allowed=False, hold_state="unknown")

    def replay(self, plan, refs, until=None):
        script = self.fingerprint()
        accepted = {}
        report = dict(day=self.day, status={}, results={}, errors={}, orders_allowed=False, hold_state="unknown")
        for stage in CLOCK:
            if stage == until:
                break
            path = self.out/stage
            status = "unclaimed"
            try:
                if path.exists():
                    status = "incomplete"
                if (path/"finish.json").exists():
                    rec = read(path/"finish.json")
                    start = datetime.fromisoformat(rec["started"])
                    end = datetime.fromisoformat(rec["finished"])
                    opened = self.identity(stage, start, script)
                    require(opened == read(path/"start.json") == {k: rec[k] for k in opened}, "identity changed")
                    status = rec["status"]
                    require(status in ("ok", "failed", "late"), "invalid status")
                    if status == "ok":
                        checked = self.verified(stage, plan, start, end)
                        require(rec["source"] == checked[1], "changed manifest digest")
                        output = self.calculate(stage, checked[0], accepted, plan, refs)
                        stored = (path/"result.json").read_bytes()
                        require(encode(output[0]) == stored and digest(stored) == rec["result"], "result changed")
                        report["results"][stage] = output[0]
                        accepted[stage] = output[1]
                    else:
                        report["errors"][stage] = rec.get("error", status)
            except Exception as exc:
                status = "invalid"
                report["errors"][stage] = str(exc)
            report["status"][stage] = status
        report["ten_verified"] = "morning" in accepted
        return accepted, report

    def inspect(self):
        verified = self.replay(*self.inputs())
        good = verified[0]
        result = verified[1]
        if "early" in good and "morning" in good:
            early = result["results"]["early"]
            ten = result["results"]["morning"]
            match = dict(direction=early["conditional"] == ten["conditional"])
            for mode in SIDES:
                a = early["groups"][mode][:5]
                b = ten["groups"][mode][:5]
                match[mode] = dict(same_order=a == b, overlap=len(set(a) & set(b)))
            result["early_vs_ten"] = match
        if "close" in good:
            for stage in ("first", "second"):
                if stage in good:
                    live = good[stage]["values"]
                    late = {k: snap(select(read(good["close"]/(k+"_minute.json")), k, self.day), self.day, 39)
                            for k in live}
                    result[stage+"_vs_close"] = review265.revisions(live, late)
        return result

    def attempt(self, stage, script):
        path = self.out/stage
        start = archive.now()
        if path.exists() or not self.inside(stage, start) or not self.claimable(stage):
            return "skipped"
        path.mkdir(exist_ok=False)
        record = self.identity(stage, start, script)
        write(path/"start.json", encode(record))
        try:
            plan = self.inputs()
            require(self.fingerprint() == script and self.claimable(stage) and self.inside(stage, archive.now()),
                    "changed program, occupied, stopped or late")
            self.collect(stage, plan[0])
            checked = self.verified(stage, plan[0], start, archive.now())
            record["source"] = checked[1]
            previous = self.replay(*plan, until=stage)[0] if stage in ("first", "second") else {}
            output = self.calculate(stage, checked[0], previous, *plan)
            raw = encode(output[0])
            write(path/"result.json", raw)
            record["result"] = digest(raw)
            require(self.fingerprint() == script and self.inputs() == plan, "inputs changed during calculation")
            status = "ok"
        except Exception as exc:
            status = "failed"
            record["error"] = str(exc)
        end = archive.now()
        if status == "ok" and (end < start or not self.inside(stage, end)):
            status = "late"
        write(path/"finish.json", encode(dict(record, status=status, finished=end.isoformat())))
        return status

    def wait(self):
        import msvcrt
        require(datetime.fromisoformat(self.asof+"T16:00:00+08:00") <= archive.now() < self.window("close")[1],
                "outside dates")
        self.inputs()
        model()
        script = self.fingerprint()
        self.out.mkdir(parents=True, exist_ok=True)
        with (self.out/"one_day.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                require(not self.stopped(), "stopped")
                evidence = dict(start=archive.now().isoformat(), pid=os.getpid(), day=self.day, program=script,
                                prior=self.plan_hash, queue=self.queue_hash, native=NATIVE,
                                branches=self.clock_hash, orders_allowed=False)
                label = "run-"+str(time.time_ns())
                write(self.out/(label+".json"), encode(evidence))
                for stage in CLOCK:
                    if (self.out/stage).exists():
                        continue
                    while not self.stopped():
                        delay = (self.window(stage)[0]-archive.now()).total_seconds()
                        if delay <= 0:
                            break
                        time.sleep(min(30., delay))
                    if self.stopped():
                        break
                    print(stage, self.attempt(stage, script), archive.now().isoformat(), flush=True)
                status = "stopped" if self.stopped() else "finished"
                write(self.out/(label+"-end.json"), encode(dict(at=archive.now().isoformat(), status=status)))
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def main(session, args):
    require(__debug__ and args in ([], ["wait"], ["stop"]), "usage: capture300.py [wait|stop]")
    if args == ["wait"]:
        session.wait()
    elif args == ["stop"]:
        session.out.mkdir(parents=True, exist_ok=True)
        (session.out/"STOP").touch(exist_ok=True)
    else:
        print(json.dumps(session.inspect(), ensure_ascii=False, allow_nan=False, indent=2))
