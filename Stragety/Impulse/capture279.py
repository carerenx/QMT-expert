# -*- coding: utf-8 -*-
# 只读检查 python Stragety/Impulse/capture279.py。一次等候 python Stragety/Impulse/capture279.py wait
# 停止后续窗口 python Stragety/Impulse/capture279.py stop。仅12月31日公开源观察，见V279.md。
# 09:35预排。10:02验双源、3至90元内、绝对涨跌<9.3%且有量，封存两列前五。10:10首读试算。
# 10:11固定首读对照，16:00独立归档。仅条件空仓5万元，急跌半预算，急涨全预算。无账户或委托。
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
import json
import os
from pathlib import Path
import sys
import time
import urllib.request

import archive125 as archive
import capture265 as base
import review265
import review271
from check_qmt253 import SOURCE, strategy
from counter_quote_core import select, snap
from observation_core import require
from quotes94 import CODES, sources


DAY = "2026-12-31"
OUT = archive.ROOT/"v279"
INPUT = archive.ROOT/"v278"
PRIOR = "21cd142b637b5df2b981d7b3d40e2608401cc459b901b4e34e125be2c949ada3"
QUEUE = "191aee26641f046e9fd6dda908c3d2a67506f9015d29ba22f11f867095fd6cf9"
NATIVE = "6ec9c49e163b639c0aba8435d6b7af5a0a17ae341d6c165494c18e04f1f60441"
EXTERNAL = {"morning": 212, "close": 424}
INDEX = {"early": 3, "first": 39, "second": 39}
read = review265.read_json
digest = base.digest
encode = base.encode
write = base.write


def fingerprint():
    here = Path(__file__)
    names = [here.name, "archive125.py", "capture265.py", "review265.py", "review271.py",
             "counter_quote_core.py", "public_book_core.py", "paired_core.py", "quotes94.py", "check_qmt253.py"]
    return digest(encode({n: digest((here.parent/n).read_bytes().replace(b"\r\n", b"\n")) for n in names}))


def model():
    require(digest(SOURCE.read_bytes().replace(b"\r\n", b"\n")) == NATIVE, "native script changed")
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0 and
            q.STOCKS == sorted(CODES[1:]), "unexpected observation mode or universe")
    return q


def inputs():
    raw = (INPUT/"plan.json").read_bytes()
    queue = (INPUT/"queue.csv").read_bytes()
    require(digest(raw) == PRIOR and digest(queue.replace(b"\r\n", b"\n")) == QUEUE, "V278 changed")
    plan = json.loads(raw)
    require(plan["day"] == DAY and plan["asof"] == base.DAY and plan["archive_passed"] is True
            and plan["orders_allowed"] is False and plan["hold_state"] == "unknown"
            and plan["status"] == "conditional_only", "wrong scope")
    stocks = list(csv.DictReader(StringIO(queue.decode("utf8"))))
    refs = {r["code"]: Decimal(r["previous_close"]) for r in stocks}
    require(len(refs) == len(stocks) == 105 and sorted(refs) == sorted(CODES[1:]) and
            all(sorted(plan[k]) == sorted(refs) for k in base.SIDES), "wrong pool")
    refs["510300"] = Decimal(str(plan["previous_close"]))
    return plan, refs


def window(stage):
    clock = base.CLOCK[stage]
    return (datetime.fromisoformat(DAY+"T"+clock[0]+":03+08:00"),
            datetime.fromisoformat(DAY+"T"+clock[1]+":00+08:00"))


def inside(stage, stamp):
    slot = window(stage)
    return stamp.utcoffset() == timedelta(hours=8) and slot[0] <= stamp < slot[1]


def folder(stage):
    return archive.OUT/DAY/stage if stage in EXTERNAL else OUT/stage


def fetch(stage, code):
    url = sources(code)["minute"]
    row = dict(code=code, url=url)
    try:
        start = archive.now()
        require(inside(stage, start) and not (OUT/"STOP").exists(), "missed or stopped")
        row["start"] = start.isoformat()
        with urllib.request.urlopen(url, timeout=8) as response:
            data = response.read()
        end = archive.now()
        row.update(end=end.isoformat(), sha256=digest(data))
        write(folder(stage)/(code+".json"), data)
        require(start <= end and inside(stage, end), "late")
    except Exception as exc:
        row.update(error=str(exc), failed_at=archive.now().isoformat())
    return row


def collect(stage, plan):
    if stage in EXTERNAL:
        require(not (archive.CHAIN/"2026-12-28"/"close").exists(), "prior gap changed")
        require(not (archive.CHAIN/DAY/stage).exists() and not folder(stage).exists(), "already captured")
        require(archive.current(archive.now()) == (DAY, stage), "wrong archive window")
        archive.run(True)
        return
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda code: fetch(stage, code), base.names(stage, plan)))
    raw = encode(rows)
    write(folder(stage)/"requests.json", raw)
    write(folder(stage)/"seal.txt", digest(raw).encode())


def verified(stage, plan, start, end):
    source = folder(stage)
    seal = (source/"seal.txt").read_text().strip()
    require(inside(stage, start) and inside(stage, end) and start <= end, "outside window")
    if stage in EXTERNAL:
        require(archive.check((DAY, stage)) == EXTERNAL[stage], "incomplete archive")
        rows = [json.loads(row) for row in (source/"requests.jsonl").read_bytes().splitlines()]
        values = source
    else:
        raw = (source/"requests.json").read_bytes()
        rows = json.loads(raw)
        require(digest(raw) == seal and [r["code"] for r in rows] == base.names(stage, plan), "changed manifest")
        values = {}
    for row in rows:
        a = datetime.fromisoformat(row["start"])
        b = datetime.fromisoformat(row["end"])
        require(start <= a <= b <= end and inside(stage, a) and inside(stage, b), "wrong request clock")
        if stage in INDEX:
            code = row["code"]
            require("error" not in row and row["url"] == sources(code)["minute"], "failed request")
            body = (source/(code+".json")).read_bytes()
            require(digest(body) == row["sha256"], "response changed")
            values[code] = snap(select(json.loads(body), code, DAY), DAY, INDEX[stage])
    return values, dict(count=len(rows), seal=seal)


def validate_refs(values, refs):
    require(set(values) == set(CODES) and all(v["reference"] == refs[k] for k, v in values.items()),
            "unexpected reference or missing quote")


def calculate(stage, data, verified_prior, plan, refs):
    if stage == "close":
        return dict(archive_only=True), data
    if stage == "early":
        validate_refs(data, refs)
        return base.order_hint(plan, data), data
    if stage == "morning":
        result = review265.morning(plan, data, day=DAY, both=True)
        validate_refs(result[0], refs)
        return result[1], result
    q = model()
    books = review271.batch(q, plan, stage, data, root=OUT, day=DAY)
    summary = {code: row["status"] for code, row in books["rows"].items()}
    result = dict(book_status=summary, same=sum(v == "ok" for v in summary.values()))
    ten = verified_prior.get("morning")
    first = books if stage == "first" else verified_prior.get("first")
    if first is None:
        return dict(result, reason="missing_first"), books
    comparisons = {}
    if stage == "second":
        result["changes"] = review265.revisions(first["values"], data)
        comparisons = review271.compare(first, books)
        result["comparable"] = sum(v["status"] == "ok" for v in comparisons.values())
    if ten is None:
        return dict(result, reason="missing_morning"), books
    for mode in base.SIDES:
        result[mode] = review271.scenario(q, mode, ten, first, comparisons, day=DAY, details=True)
    return result, books

def identity(stage, stamp, script):
    return dict(day=DAY, stage=stage, started=stamp.isoformat(), prior=PRIOR, queue=QUEUE,
                program=script, native=NATIVE, orders_allowed=False, hold_state="unknown")


def replay(plan, refs, until=None):
    script = fingerprint()
    accepted = {}
    report = dict(day=DAY, status={}, results={}, errors={}, orders_allowed=False, hold_state="unknown")
    for stage in base.CLOCK:
        if stage == until:
            break
        path = OUT/stage
        status = "unclaimed"
        try:
            if path.exists():
                status = "incomplete"
                if (path/"finish.json").exists():
                    rec = read(path/"finish.json")
                    start = datetime.fromisoformat(rec["started"])
                    end = datetime.fromisoformat(rec["finished"])
                    opened = identity(stage, start, script)
                    require(opened == read(path/"start.json") == {k: rec[k] for k in opened}, "identity changed")
                    status = rec["status"]
                    require(status in ("ok", "failed", "late"), "invalid status")
                    if status == "ok":
                        checked = verified(stage, plan, start, end)
                        require(rec["source"] == checked[1], "different archive")
                        output = calculate(stage, checked[0], accepted, plan, refs)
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
    return accepted, report


def inspect():
    plan = inputs()
    checked = replay(*plan)
    good = checked[0]
    result = checked[1]
    result["ten_verified"] = "morning" in good
    if "early" in good and "morning" in good:
        early = result["results"]["early"]
        ten = result["results"]["morning"]
        match = dict(direction=early["conditional"] == ten["conditional"])
        for mode in base.SIDES:
            a = early["groups"][mode][:5]
            b = ten["groups"][mode][:5]
            match[mode] = dict(same_order=a == b, overlap=len(set(a) & set(b)))
        result["early_vs_ten"] = match
    if "close" in good:
        for stage in ("first", "second"):
            if stage in good:
                live = good[stage]["values"]
                late = {k: snap(select(read(good["close"]/(k+"_minute.json")), k, DAY), DAY, 39) for k in live}
                result[stage+"_vs_close"] = review265.revisions(live, late)
    return result


def attempt(stage, script):
    path = OUT/stage
    start = archive.now()
    if path.exists() or (OUT/"STOP").exists() or not inside(stage, start):
        return "skipped"
    path.mkdir(exist_ok=False)
    record = identity(stage, start, script)
    write(path/"start.json", encode(record))
    try:
        plan = inputs()
        require(fingerprint() == script and not (OUT/"STOP").exists() and inside(stage, archive.now()),
                "changed program, stopped or late")
        collect(stage, plan[0])
        checked = verified(stage, plan[0], start, archive.now())
        record["source"] = checked[1]
        previous = replay(*plan, until=stage)[0] if stage in ("first", "second") else {}
        output = calculate(stage, checked[0], previous, *plan)
        raw = encode(output[0])
        write(path/"result.json", raw)
        record["result"] = digest(raw)
        status = "ok"
    except Exception as exc:
        status = "failed"
        record["error"] = str(exc)
    end = archive.now()
    if status == "ok" and (end < start or not inside(stage, end)):
        status = "late"
    write(path/"finish.json", encode(dict(record, status=status, finished=end.isoformat())))
    return status


def run():
    import msvcrt
    require(datetime.fromisoformat("2026-12-30T16:00:00+08:00") <= archive.now() < window("close")[1],
            "outside dates")
    inputs()
    model()
    script = fingerprint()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/"one_day.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            require(not (OUT/"STOP").exists(), "stopped")
            evidence = dict(start=archive.now().isoformat(), pid=os.getpid(), day=DAY, program=script,
                            prior=PRIOR, queue=QUEUE, native=NATIVE, orders_allowed=False)
            label = "run-"+str(time.time_ns())
            write(OUT/(label+".json"), encode(evidence))
            for stage in base.CLOCK:
                if (OUT/stage).exists():
                    continue
                while not (OUT/"STOP").exists():
                    delay = (window(stage)[0]-archive.now()).total_seconds()
                    if delay <= 0:
                        break
                    time.sleep(min(15., delay))
                if (OUT/"STOP").exists():
                    break
                print(stage, attempt(stage, script), archive.now().isoformat(), flush=True)
            status = "stopped" if (OUT/"STOP").exists() else "finished"
            write(OUT/(label+"-end.json"), encode(dict(at=archive.now().isoformat(), status=status)))
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    require(__debug__ and sys.argv[1:] in ([], ["wait"], ["stop"]), "usage: capture279.py [wait|stop]")
    if sys.argv[1:] == ["wait"]:
        run()
    elif sys.argv[1:] == ["stop"]:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT/"STOP").touch(exist_ok=True)
    else:
        print(json.dumps(inspect(), ensure_ascii=False, allow_nan=False, indent=2))
