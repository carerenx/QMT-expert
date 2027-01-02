# -*- coding: utf-8 -*-
# python -I -B -S -X utf8 Stragety/Impulse/exact337.py --cash 30000.00
# V337.md。仅生成原105单轮PAPER包，在已确认开轮日的首批计算整手金额，复核用独立分数算法。
# 急跌半仓12日及第4日确认、急涨3日、成交和后续重试不变。无交易接口。
import argparse
import csv
from hashlib import sha256
import inspect
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(HERE))
from bundle_round312 import build, filename, tag
from paper_bundle311 import MODULES, amount, archive, replace


OUT = HERE.parents[1]/"output"/"impulse"/"v337"


def exact_first(cents, limits, full_volume, half, joint=False):
    # Monetary unit = 1/120 of a millionth of a yuan. Every split by 1..5 and half is exact.
    extra = 2520 if joint else 1520
    minimum = (10 if joint else 5)*1000000
    floors = {}
    for c, price in limits.items():
        fee = price*extra+max(minimum, price*300)
        floors[c] = ((price*1000000+fee)*102//1000000+1)*1200000
    nav = cents*1200000
    left = nav//2 if half else nav
    grouped = full_volume and left >= sum(floors.values())
    demand = {}
    for i, c in enumerate(sorted(sorted(limits), key=floors.get, reverse=True)):
        count = 5-i
        if left % count:
            raise ValueError("首批预算不能整除")
        slot = max(floors[c], left//count) if grouped else left//count
        left -= slot
        room = min(slot, nav//4)
        # One lot at a price of p fen costs p yuan before fees.
        base = 120*limits[c]
        by_minimum = (room-120*minimum)//(base*(1000000+extra))
        by_rate = room//(base*(1000300+extra))
        demand[c] = max(0, min(by_minimum, by_rate))*100
    return demand


def audit_first(cents, limits, full_volume, half, joint=False):
    from fractions import Fraction
    nav = Fraction(cents, 100)
    extra = Fraction(252 if joint else 152, 100000)
    minimum = 10 if joint else 5

    def debit(gross):
        return gross*(1+extra)+max(minimum, gross*Fraction(3, 10000))

    floor = {c: Fraction(int(102*debit(p))+1, 100) for c, p in limits.items()}
    available = nav/2 if half else nav
    groups = full_volume and sum(floor.values()) <= available
    demand = {}
    for k, c in enumerate(sorted(sorted(limits), key=floor.get, reverse=True)):
        share = available/(5-k)
        allocation = max(floor[c], share) if groups else share
        available -= allocation
        room = min(nav/4, allocation)
        price = limits[c]
        low = 0
        high = int(room//price)+1
        while high-low > 1:
            n = (low+high)//2
            if debit(price*n) <= room:
                low = n
            else:
                high = n
        demand[c] = low*100
    return demand


def identity(cents):
    return tag(cents).replace("Impulse312_", "Impulse312Exact_")


def verify_inputs():
    root = HERE.parents[1]
    with (HERE/"V318_files.csv").open(encoding="utf8") as f:
        checks = {Path(r["file"]).name: r["sha256"] for r in csv.DictReader(f)}
    paths = [HERE/(module+".py") for module in MODULES+("review_round312", "bundle_round312", "paper_bundle311")]
    paths.extend(root/"Stragety"/"MyPy-Q"/("QMT_宽基脉冲_v312_确认首轮模拟"+s) for s in (".py", ".md"))
    for p in paths:
        if sha256(p.read_text(encoding="utf8").encode()).hexdigest() != checks[p.name]:
            raise ValueError("V318冻结文件不一致 "+p.name)


def change_script(source):
    source = replace(source, 'NAME = "Impulse312_"', 'NAME = "Impulse312Exact_"')
    source = replace(source, "# 首批按整数分合计2%预留，再与未进位余额比较。算术核查见同名说明。",
                     "# 确认首轮当天第一批按整数计算含费手数，后续原规则。独立精算账，见同名说明。")
    source = replace(source, "    apply_round(state, old)\n",
                     '    apply_round(state, old)\n    state["first_math"] = "integer337"\n')
    source = replace(source, '    require("clock" in state and state["run"]',
                     '    require(state.get("first_math") == "integer337", "精算账版本不一致")\n'
                     '    require("clock" in state and state["run"]')
    head = "def propose(state, minute, quotes, cash, sellable):"
    source = replace(source, head, inspect.getsource(exact_first)+"\n\n"+head)
    marker = "    requests = []\n    for code in sorted(names):"
    source = replace(source, marker, '''    exact = None
    if side == 1 and minute == 41 and state["clock"]["first"] == state["day"]:
        require(state["phase"] == "hold" and not state["opening"] and not state["positions"]
                and not state["refill"] and not state["orders"] and cash == INITIAL_CASH
                and len(names) == 5 and state["exposure"] in (.5, 1.), "首批本金或状态有误")
        limits = {c: int(round(limit_price(quotes[c], 1)*100)) for c in names}
        active = all(quotes[c]["volume"] > 0 for c in names)
        exact = exact_first(CAPITAL_FEN, limits, active, state["exposure"] == .5)
'''+marker)
    line = "            need = int(min(slot / 1.00182, (slot - 5) / 1.00152) / price / 100) * 100"
    return replace(source, line, '            if exact is not None:\n                need = exact[code]\n'
                   '            else:\n    '+line)


def change_review(modules):
    main = modules["__main__.py"].decode()
    main = replace(main, 'Path.home()/("Impulse312_"', 'Path.home()/("Impulse312Exact_"')
    marker = "    signal = screen(s, old, cents)"
    main = replace(main, marker, '    check(s.get("first_math") == "integer337", "精算日账标识错误")\n'+marker)
    modules["__main__.py"] = main.encode()
    review = modules["paper_review296.py"].decode()
    head = "def issue(s, account, minute, step, buy_at, buyers, reserve_fn=None):"
    review = replace(review, head, inspect.getsource(audit_first)+"\n\n"+head)
    marker = "    issued = []\n    reserved = 0."
    review = replace(review, marker, '''    exact = None
    if side == 1 and minute == 41 and s["clock"]["first"] == s["day"]:
        check(s["phase"] == "hold" and not s["opening"] and not s["refill"] and not orders
              and not account["pos"] and len(names) == 5 and account["cash"] == s["capital"], "首批状态错误")
        limits = {c: int(round(ceiling(data[c], 1)*100)) for c in names}
        active = all(data[c]["volume"] > 0 for c in names)
        exact = audit_first(int(round(s["capital"]*100)), limits, active, s["exposure"] == .5)
'''+marker)
    old = """            want = int(room/(price*100))*100
            while want > 0 and cost(want*price) > room:
                want -= 100"""
    review = replace(review, old, "            if exact is not None:\n                want = exact[code]\n"
                     "            else:\n"+"\n".join("    "+s for s in old.splitlines()))
    modules["paper_review296.py"] = review.encode()
    return modules


def package(cents):
    verify_inputs()
    name = filename(cents)
    with ZipFile(BytesIO(build(cents))) as archive312:
        code = change_script(archive312.read(name+".py").decode())
        notes = archive312.read(name+".md").decode()
        review = archive312.read("Review312.pyz")
    with ZipFile(BytesIO(review)) as reader:
        modules = change_review({n: reader.read(n) for n in reader.namelist()})
    for path, text in modules.items():
        compile(text, path, "exec")
    compile(code, name+".py", "exec")
    notes = replace(notes, tag(cents), identity(cents))
    notes = replace(notes, "V312 确认后只模拟一轮", "V312 首批精算版（V337）")
    notes = replace(notes, "## 离线检查", """## 精算范围

仅空仓确认开轮日首次申请按起始本金的整数分及整数费用求手数。持有中补齐、再申请、追加、退出均沿用原逻辑。
本包只用于离线核算，独立的精算账不承接旧账。仅用随包复核程序，禁止混用文件或重复启动试验。
历史证据和未通过的收益风险项目见仓库 Stragety/Impulse/V337.md。

## 离线检查""")
    payload = {name+".py": code.encode(), name+".md": notes.encode(), "Review312.pyz": archive(modules)}
    payload["SHA256.txt"] = "".join(sha256(v).hexdigest()+"  "+k+"\n" for k, v in payload.items()).encode()
    return archive(payload)


def publish(folder, cents):
    payload = package(cents)
    folder.mkdir(exist_ok=True, parents=True)
    target = folder/(filename(cents)+"_Exact_PAPER.zip")
    try:
        with target.open("xb") as f:
            f.write(payload)
    except FileExistsError:
        if target.read_bytes() != payload:
            raise ValueError("已有精算包内容不同，原件保留")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="原105单轮PAPER首批精算，离线打包")
    parser.add_argument("--cash", type=amount, required=True)
    output = publish(OUT, parser.parse_args().cash)
    print(output, sha256(output.read_bytes()).hexdigest())
