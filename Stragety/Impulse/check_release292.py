# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_release292.py。见V292.md。用单文件核查入口逐只遮掉已存的开轮日记录。
# 先运行check_gap292.py。额外保留原有异常标记，核查目录内历史输入，不写模拟账本。
import csv
from hashlib import sha256
import json
from zipfile import ZipFile

from check_gap292 import OUT, ROOT, write
from rank_gap292 import ETF, inspect


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    with (OUT/"groups.csv").open(encoding="utf-8-sig", newline="") as f:
        seeds = [r for r in csv.DictReader(f) if r["hidden"] == "1" and r["triggered"] == "1"]
    assert len(seeds) == 47
    results = []
    path = ROOT/"v289"/"historical_only.zip"
    before = sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as z:
        for seed in seeds:
            s = json.loads(z.read(seed["day"]+".json"))
            fields = ("day", "dates", "prior", "decision_start", "captured", "opening")
            partial = {k: s[k] for k in fields}
            known = [c for c, q in s["snapshot"].items() if q["outside"]]
            partial["known_outside"] = known
            for name in ("absent", "ref"):
                count = 0
                held = 0
                masked = 0
                trials = 0
                for code, q in s["snapshot"].items():
                    if code == ETF:
                        continue
                    trials += 1
                    partial["snapshot"] = {k: v for k, v in s["snapshot"].items() if k != code}
                    partial["verified_refs"] = {code: q["ref"]} if name == "ref" else {}
                    result = inspect(partial)
                    assert not result["orders_allowed"] and result["missing"] == [code]
                    assert result["missing_held"] == ([code] if code in s["opening"] else [])
                    assert result["outside"] == sorted(known)
                    if result["unique_order"]:
                        assert not known and result["unique_order"] == s["targets"]
                        count += 1
                        held += int(bool(result["missing_held"]))
                    if known and known == [code]:
                        old = inspect(dict(partial, known_outside=[]))
                        masked += int(bool(old["unique_order"]))
                assert trials == 105 and count+masked == int(seed[name+"_released"])
                assert count == (0 if known else int(seed[name+"_certain"]))
                results.append(dict(day=s["day"], side=s["mode"], evidence=name, cases=trials,
                                    outside=" ".join(sorted(known)), lost_flag_output=masked,
                                    published=count, missing_held=held, sole_ranking=count-held))
            if len(results) % 20 == 0:
                print("Verified", len(results)*105, "calls", flush=True)
    assert before == sha256(path.read_bytes()).hexdigest()
    write("release", results)
    print("Original unchanged", before, "cases", sum(r["cases"] for r in results))
    for k in ("absent", "ref"):
        subset = [r for r in results if r["evidence"] == k]
        print(k, sum(r["published"] for r in subset), sum(r["missing_held"] for r in subset),
              sum(r["lost_flag_output"] for r in subset))


if __name__ == "__main__":
    run()
