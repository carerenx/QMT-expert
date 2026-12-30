# -*- coding: utf-8 -*-
# python Stragety/Impulse/smoke_prior290.py。见V290.md。三次独立启动V288模拟，检查两种价格输入。
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import pandas as pd

from check_paper288 import Market, model
from check_prior290 import BASE, OUT, read_table, write
from main_data import ROOT
from selection_core import assemble_pool, market_cache


def verify(m, case, root, tape):
    desk = Market(m, model())
    first = desk.dates.index(case["start"])
    end = desk.dates.index(case["none_first"])
    folder = root/case["start"]
    folder.mkdir()
    days = desk.dates[first-11:first]
    files = {}
    for method in ("daily", "ten"):
        p = root/(case["start"]+"_"+method+".csv")
        header = "day,code,"+("low,high" if method == "daily" else "ten")
        lines = [header]
        for day in days:
            frame = tape.loc[day]
            assert len(frame) == 241 and frame.index[30].strftime("%H%M%S") == "100000"
            price = str(frame.low.min())+","+str(frame.high.max()) if method == "daily" else str(frame.close.iloc[30])
            lines.append(day+",510300,"+price)
        p.write_text("\n".join(lines)+"\n", encoding="utf-8-sig")
        files[method] = p
    fresh = []
    left = 0
    for i in range(first, end+1):
        state = desk.session(i)
        if i == first:
            assert not state["opening"] and state["initial"] == 50000
        if not left and state["targets"]:
            fresh.append(state["day"])
        left = state["left"]
        (folder/(state["day"]+".json")).write_text(json.dumps(state, sort_keys=True, allow_nan=False), encoding="utf8")
    assert fresh[0] == case["paper"]
    row = dict(start=case["start"], dates=end-first+1, paper=fresh[0])
    original = {p: p.read_bytes() for p in folder.glob("*.json")}
    for name in ("none", "daily", "ten"):
        cmd = [sys.executable, "-B", "-S", "-X", "utf8"]
        if name == "none":
            cmd.append("paper_clock289.py")
        else:
            cmd.extend(["prior_clock290.py", str(files[name])])
        cmd.append(str(folder))
        result = json.loads(subprocess.check_output(cmd, cwd=root))
        assert result["days"] == len(original)
        found = result["first_common" if name == "none" else "first_if_verified"]
        assert found == case[name+"_first"]
        if name != "none":
            assert result["first_without_history"] == case["none_first"]
            assert " ".join(map(str, result["initial"])) == case[name+"_states"]
        row[name] = found
    assert original == {p: p.read_bytes() for p in folder.glob("*.json")}
    return row


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    source = {r["start"]: r for r in read_table("V290_starts.csv")}
    OUT.mkdir(parents=True, exist_ok=True)
    codes = model().STOCKS
    cache = market_cache(codes, OUT)
    assert len(cache[0]) == 106 and len(cache[1]) == 1437
    m = assemble_pool("original", codes, cache[0], cache[1])
    tape = pd.read_parquet(ROOT/"v64/data/510300.pq", filters=[
        ("timestamp", ">=", m.days[0]), ("timestamp", "<", m.days[-1]+pd.Timedelta(days=1))]).set_index("timestamp")
    results = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("paper_clock289.py", "prior_clock290.py"):
            shutil.copyfile(BASE/name, root/name)
        for day in ("20230109", "20241022", "20260325"):
            row = verify(m, source[day], root, tape)
            results.append(row)
            print(row, flush=True)
    write("smoke", results)


if __name__ == "__main__":
    run()
