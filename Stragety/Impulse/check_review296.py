# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_review296.py。先执行rebuild296.py，见V296.md。验证和打包只读核对工具。
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from main_data import ROOT
from paper_review296 import examine, inspect, parse

HERE = Path(__file__).resolve().parent
OUT = ROOT/"v296"
APP = OUT/"Review291.pyz"
STARTS = ("20220104", "20230109", "20241022", "20260325")


def build():
    with ZipFile(APP, "w") as z:
        for name in ("paper_clock289", "prior_clock290", "paper_review296"):
            path = HERE/(name+".py")
            target = "__main__.py" if name == "paper_review296" else path.name
            z.writestr(ZipInfo(target), path.read_bytes().replace(b"\r\n", b"\n"), compress_type=ZIP_DEFLATED)
    print(APP.name, sha256(APP.read_bytes()).hexdigest(), flush=True)


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def packaged(folder, ok):
    result = subprocess.run([sys.executable, "-B", "-I", "-S", "-X", "utf8", str(APP.resolve()), str(folder)],
                            cwd=folder, capture_output=True, encoding="utf8")
    if ok:
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)
    assert result.returncode == 1 and "无法核实" in result.stderr and not result.stdout


def mutate(cases, name, s, old, edit, accepted=False):
    original = json.loads(json.dumps(s))
    edit(original)
    assert original != s
    try:
        examine(original, old)
    except (ValueError, KeyError, ArithmeticError, TypeError) as exc:
        assert not accepted, (name, exc)
        cases.append(dict(day=s["day"], case=name, rejected=1, message=str(exc)))
    else:
        assert accepted, name
        cases.append(dict(day=s["day"], case=name, rejected=0, message="内部一致，不能鉴别来源"))


def counterexamples(z):
    cases = []
    prev = None
    for day in sorted(z.namelist()):
        s = parse(z.read(day))
        if s["day"] == "20220104":
            mutate(cases, "启动预热时刻", s, prev, lambda v: v["clock"]["origin"]["minute"].update(end="2022-01-04T10:01:00"))
            mutate(cases, "启动历史", s, prev, lambda v: v["clock"]["origin"]["minute"]["rows"][0].update(count=235))
            mutate(cases, "开轮计时", s, prev, lambda v: v["clock"].update(after=[2]))
            # Deliberately undetectable: both hypothetical turnover measures agree with the same price.
            def scale(v):
                row = v["snapshot"]["510300"]
                row["volume"] *= 2
                row["amount"] *= 2
            mutate(cases, "同倍改基金分钟量额", s, prev, scale, True)
        if s["day"] == "20220208":
            key = next(iter(s["orders"]))
            changes = {
                "信号跨窗": lambda v: v.update(captured="2022-02-08T10:05:00"),
                "目标次序": lambda v: v["targets"].reverse(),
                "重合历史变化": lambda v: v["prior"]["510300"][0].__setitem__(0, 4.5),
                "分钟时刻": lambda v: v["evidence"]["41"].update(at="2022-02-08T10:11:00"),
                "分钟量额": lambda v: v["evidence"]["41"]["quotes"]["000960"].update(amount=1),
                "漏分钟": lambda v: v["evidence"].pop("42"),
                "少报一笔": lambda v: v["evidence"]["41"]["issued"].pop(),
                "委托数量": lambda v: v["orders"][key].update(qty=200),
                "申报价": lambda v: v["orders"][key].update(limit=21.15),
                "成交明细": lambda v: v["orders"][key]["deals"]["41"].__setitem__(1, 21.02),
                "模拟费用": lambda v: v["orders"][key].update(fees=5.),
                "分钟持仓": lambda v: v["evidence"]["43"]["positions"].update({"000960": 200}),
                "分钟现金": lambda v: v["evidence"]["43"].update(cash=10000.),
                "余额": lambda v: v.update(cash=10000.),
                "期末持股": lambda v: v["positions"].update({"000960": 200}),
                "剩余预算": lambda v: v["budget"].update({"000960": 1500.}),
                "可卖股数": lambda v: v["free"].update({"000960": 100}),
                "未结束": lambda v: v.update(done=False),
                "当天漏窗": lambda v: v["missed"].append([40, 41]),
            }
            for name, edit in changes.items():
                mutate(cases, name, s, prev, edit)
        if s["day"] == "20220818":
            mutate(cases, "新增股票上市日", s, prev, lambda v: v["actions"]["600570"].__setitem__(3, "20220818"))
            mutate(cases, "未到账分红", s, prev, lambda v: v["due"].clear())
            mutate(cases, "冻结股票", s, prev, lambda v: v["locks"].clear())
        if s["day"] == "20250407":
            key = next(k for k, o in s["orders"].items() if o["code"] == "600588")
            mutate(cases, "重复申请", s, prev, lambda v: v["orders"].update(copy=v["orders"][key]))
        if s["day"] == "20260112":
            key = next(k for k, o in s["orders"].items() if o["filled"] == 0)
            mutate(cases, "零成交伪报成交", s, prev, lambda v: v["orders"][key].update(final=v["orders"][key]["qty"]))
        if not any(r["case"] == "分笔只记首笔" for r in cases):
            key = next((k for k, o in s["orders"].items() if len(o["deals"]) > 1), None)
            if key:
                first = s["orders"][key]["deals"]
                mutate(cases, "分笔只记首笔", s, prev, lambda v: v["orders"][key].update(
                    deals={min(first, key=int): first[min(first, key=int)]}))
        prev = s
    assert len(cases) == 29 and sum(r["rejected"] for r in cases) == 28
    save("cases", cases)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    build()
    with (HERE/"V291_sessions.csv").open(encoding="utf8", newline="") as f:
        records = list(csv.DictReader(f))
    summaries = []
    for start in STARTS:
        with ZipFile(OUT/(start+".zip")) as z, TemporaryDirectory(dir=OUT) as tmp:
            folder = Path(tmp).resolve()
            names = sorted(z.namelist())
            known = [r for r in records if r["start"] == start]
            assert names == [r["day"]+".json" for r in known]
            for name in names:
                (folder/name).write_bytes(z.read(name))
            rows = list(inspect((n, (folder/n).read_bytes()) for n in names))
            for r, ref in zip(rows, known, strict=True):
                assert r["day"] == ref["day"] and round(r["cash"], 6) == float(ref["cash"])
                assert r["requests"] == int(ref["orders"]) and r["fills"] == int(ref["fills"])
                assert int(ref["fresh"]) == r["fresh"] and int(ref["qualified"]) == r["qualified"]
            verified = packaged(folder, True)
            assert verified["last"] == rows[-1] and verified["days"] == len(rows)
            assert sorted(p.name for p in folder.iterdir()) == names
            assert all((folder/n).read_bytes() == z.read(n) for n in names)
            summary = dict(start=start, end=rows[-1]["day"], days=len(rows), **verified["totals"],
                           fees=verified["fees"], cash=round(rows[-1]["cash"], 6),
                           due=round(rows[-1]["due"], 6), held=rows[-1]["held"])
            summaries.append(summary)
            print(summary, flush=True)
            if start == STARTS[0]:
                counterexamples(z)
                (folder/names[1]).write_text("{}", encoding="utf8")
                packaged(folder, False)
    assert sum(r["days"] for r in summaries) == len(records) == 1288
    save("summary", summaries)


if __name__ == "__main__":
    run()
