# -*- coding: utf-8 -*-
# 离线验证 python Stragety/Impulse/rebuild296.py。需V289、V291原缓存，详见V296.md。
# 只用验证过的研究行情在隔离目录重建V291模拟账。旧账只读，不连接交易端。
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from check_native291 import Terminal, markets, read
from main_data import ROOT

OUT = ROOT/"v296"
STARTS = ("20220104", "20230109", "20241022", "20260325")


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    pool = markets()
    records = read("V291_sessions.csv")
    assert len(records) == 1288
    with ZipFile(ROOT/"v289/historical_only.zip") as ref:
        for start in STARTS:
            rows = [r for r in records if r["start"] == start]
            assert rows[0]["day"] == start
            dest = OUT/(start+".zip")
            with TemporaryDirectory(dir=OUT) as tmp, ZipFile(Path(tmp)/"case.zip", "w", ZIP_DEFLATED) as z:
                desk = Terminal(pool[0], pool[1], tmp)
                first = desk.dates.index(start)
                for i, expected in enumerate(rows, first):
                    s = desk.session(i)
                    day = s["day"]
                    assert day == expected["day"]
                    assert len(s["orders"]) == int(expected["orders"])
                    assert sum(len(o["deals"]) for o in s["orders"].values()) == int(expected["fills"])
                    assert round(s["cash"], 6) == float(expected["cash"])
                    assert int(s["clock"]["qualified"]) == int(expected["qualified"])
                    if start == STARTS[0]:
                        original = {k: v for k, v in s.items() if k != "clock"}
                        assert original == json.loads(ref.read(day+".json"))
                    z.writestr(day+".json", desk.ledger.read_bytes())
                    if (i-first+1) % 250 == 0:
                        print("matched", day, flush=True)
                z.close()
                (Path(tmp)/"case.zip").replace(dest)
                print(start, "matched", len(rows), "days", flush=True)


if __name__ == "__main__":
    run()
