# -*- coding: utf-8 -*-
# 离线状态 python Stragety/Impulse/capture265.py。单次等候 python Stragety/Impulse/capture265.py wait
# 停止后续窗口 python Stragety/Impulse/capture265.py stop。仅12月30日公开行情采集，见V265.md。
# 09:35读09:33并按原条件排序。10:02与16:00走原V125，10:10和10:11独立读10:09。无账户或交易。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
import urllib.request

import archive125
from counter_quote_core import select, snap
from observation_core import require
from quotes94 import CODES, sources

DAY = "2026-12-30"
OUT = archive125.ROOT/"v265"
LADDER = archive125.ROOT/"v264"/"plan.json"
PRIOR = "dd1bbb839f708bcf139971d6afe51c4960dc96a3c2828fa3aee5dd51d98edcde"
CLOCK = {"early": ("09:35", "09:36"), "morning": ("10:02", "10:05"),
         "first": ("10:10", "10:11"), "second": ("10:11", "10:12"), "close": ("16:00", "23:00")}
OFFICIAL_ENTRY = ("morning", "close")
SIDES = ("dip", "jump")


def now():
    return archive125.now()


def window(stage):
    start = datetime.fromisoformat(DAY+"T"+CLOCK[stage][0]+":03+08:00")
    end = datetime.fromisoformat(DAY+"T"+CLOCK[stage][1]+":00+08:00")
    return start, end


def inside(stage, when):
    bounds = window(stage)
    return when.utcoffset() == timedelta(hours=8) and bounds[0] <= when < bounds[1]


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False).encode()


def write(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def digest(raw):
    return sha256(raw).hexdigest()


def program():
    return digest(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))


def ladder():
    raw = LADDER.read_bytes()
    require(digest(raw) == PRIOR, "V264 changed")
    plan = json.loads(raw)
    require(plan["day"] == DAY and plan["asof"] == "2026-12-29" and plan["hold_state"] == "unknown"
            and plan["orders_allowed"] is False and plan["archive_passed"] is False, "unexpected scope")
    require(CODES[0] == "510300" and len(set(CODES)) == len(CODES) == 106 and all(
        sorted(plan[k]) == sorted(CODES[1:]) for k in SIDES), "universe mismatch")
    return plan


def names(stage, plan):
    if stage == "early":
        return list(CODES)
    require(stage in ("first", "second"), "not a standalone sample")
    codes = list(dict.fromkeys(["510300"]+plan["dip"][:10]+plan["jump"][:10]))
    require(len(codes) == 20, "different V264 front")
    return codes


def order_hint(plan, values):
    require(set(values) == set(CODES), "incomplete names")
    eligible = set()
    for code, row in values.items():
        price = Fraction(row["close"])
        change = price / Fraction(row["reference"]) - 1
        require(abs(change) < Fraction(12, 100), "review reference " + code)
        if code != "510300" and 3 < price < 90 and abs(change) < Fraction(93, 1000) and row["volume"] > 0:
            eligible.add(code)
    fund = values["510300"]
    require(fund["volume"] > 0, "ETF volume missing")
    ratio = Fraction(fund["close"]) / Fraction(fund["reference"])
    mode = "cash"
    if ratio < Fraction(plan["dip_ratio"]):
        mode = "dip"
    elif ratio > Fraction(plan["jump_ratio"]):
        mode = "jump"
    queues = {s: sorted(plan[s], key=lambda c: c not in eligible)[:10] for s in SIDES}
    return dict(conditional=mode, groups=queues, qualified=len(eligible), hold_state="unknown", orders_allowed=False)


def fetch(stage, folder, code):
    url = sources(code)["minute"]
    row = dict(code=code, url=url)
    try:
        start = now()
        require(inside(stage, start) and not (OUT/"STOP").exists(), "missed or stopped")
        row["start"] = start.isoformat()
        with urllib.request.urlopen(url, timeout=8) as response:
            data = response.read()
        end = now()
        row.update(end=end.isoformat(), sha256=digest(data))
        write(folder/(code+".json"), data)
        require(start <= end and inside(stage, end), "late")
    except Exception as exc:
        row.update(error=str(exc), failed_at=now().isoformat())
    return row


def read_batch(stage, folder, plan):
    raw = (folder/"requests.json").read_bytes()
    rows = json.loads(raw)
    require(digest(raw) == (folder/"seal.txt").read_text() and
            [r["code"] for r in rows] == names(stage, plan), "changed manifest or codes")
    values = {}
    for row in rows:
        code = row["code"]
        require("error" not in row and row["url"] == sources(code)["minute"], "failed request " + code)
        start = datetime.fromisoformat(row["start"])
        end = datetime.fromisoformat(row["end"])
        require(inside(stage, start) and inside(stage, end) and start <= end, "late " + code)
        body = (folder/(code+".json")).read_bytes()
        require(digest(body) == row["sha256"], "changed response " + code)
        require(body.strip(), "empty response " + code)
        values[code] = snap(select(json.loads(body), code, DAY), DAY, 3 if stage == "early" else 39)
    return values


def collect(stage, folder, plan):
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda code: fetch(stage, folder, code), names(stage, plan)))
    raw = encode(rows)
    write(folder/"requests.json", raw)
    write(folder/"seal.txt", digest(raw).encode())
    values = read_batch(stage, folder, plan)
    result = order_hint(plan, values) if stage == "early" else {}
    write(folder/"result.json", encode(dict(result, count=len(rows), seal=digest(raw), prior=PRIOR)))
    return len(rows)


def archive(stage):
    require(stage in OFFICIAL_ENTRY and inside(stage, now()), "outside V125 window")
    require(not (archive125.CHAIN/"2026-12-28"/"close").exists(), "previous gap changed")
    for root in (archive125.CHAIN, archive125.OUT):
        require(not (root/DAY/stage).exists(), "window already claimed")
    require(archive125.current(now()) == (DAY, stage), "wrong V125 date")
    archive125.run(True)
    return archive125.check((DAY, stage))


def attempt(stage, plan, fingerprint):
    path = OUT/stage
    if path.exists() or (OUT/"STOP").exists() or not inside(stage, now()):
        return "skipped"
    path.mkdir(exist_ok=False)
    started = now()
    evidence = dict(stage=stage, started=started.isoformat(), prior=PRIOR, program=fingerprint)
    write(path/"start.json", encode(evidence))
    try:
        require(inside(stage, started) and not (OUT/"STOP").exists(), "late start or stopped")
        require(program() == fingerprint and ladder() == plan, "inputs changed")
        size = archive(stage) if stage in OFFICIAL_ENTRY else collect(stage, path, plan)
        evidence["count"] = size
        source = archive125.OUT/DAY/stage if stage in OFFICIAL_ENTRY else path
        evidence["seal"] = (source/"seal.txt").read_text().strip()
        status = "ok"
    except Exception as exc:
        status = "failed"
        evidence["error"] = str(exc)
    finished = now()
    if status == "ok" and (finished < started or not inside(stage, finished)):
        status = "late"
    write(path/"finish.json", encode(dict(evidence, finished=finished.isoformat(), status=status)))
    return status


def wait_for_day(plan, fingerprint):
    for stage in CLOCK:
        if (OUT/"STOP").exists():
            return "stopped"
        if (OUT/stage).exists():
            continue
        start = window(stage)[0]
        print("waiting", stage, start.isoformat(), flush=True)
        while True:
            if (OUT/"STOP").exists():
                return "stopped"
            delay = (start-now()).total_seconds()
            if delay <= 0:
                break
            time.sleep(min(delay, 15.))
        print(stage, attempt(stage, plan, fingerprint), now().isoformat(), flush=True)
    return "finished"


def run():
    # An exclusive local byte lock is released on exit, including an unexpected process exit.
    import msvcrt
    require(datetime.fromisoformat("2026-12-29T19:00:00+08:00") <= now() < window("close")[1], "outside date")
    plan = ladder()
    fingerprint = program()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/"one_day.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            require(not (OUT/"STOP").exists(), "stopped")
            meta = dict(start=now().isoformat(), pid=os.getpid(), day=DAY, program=fingerprint, prior=PRIOR)
            label = "run-" + str(time.time_ns())
            write(OUT/(label+".json"), encode(meta))
            print("bound", meta, flush=True)
            status = wait_for_day(plan, fingerprint)
            write(OUT/(label+"-end.json"), encode(dict(status=status, at=now().isoformat())))
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def inspect():
    print("local", now().isoformat(), "stopped", (OUT/"STOP").exists(), "plan", ladder()["day"])
    for stage in CLOCK:
        folder = OUT/stage
        if (folder/"finish.json").exists():
            print((folder/"finish.json").read_text(encoding="utf8"))
        else:
            print(stage, "claimed" if folder.exists() else "unclaimed", window(stage)[0].isoformat())


if __name__ == "__main__":
    require(__debug__ and sys.argv[1:] in ([], ["wait"], ["stop"]), "usage: capture265.py [wait|stop]")
    if sys.argv[1:] == ["wait"]:
        run()
    elif sys.argv[1:] == ["stop"]:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT/"STOP").touch(exist_ok=True)
    else:
        inspect()
