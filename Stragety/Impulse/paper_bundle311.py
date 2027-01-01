# -*- coding: utf-8 -*-
# python -I -B -S -X utf8 Stragety/Impulse/paper_bundle311.py --cash 30000.00。V311.md。
# 按模拟本金分目录打包原V302单文件、普通复核与第4日复核。仅PAPER，不运行模型、不读日账。
import argparse
import ast
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/"output"/"impulse"/"v311"
SOURCE = HERE.parent/"MyPy-Q"/"QMT_宽基脉冲_v302_逐日计时模拟.py"
DIGEST = "85ad706f04f34b00c04811b5d57e1961d14b0301d3b6e57c8fe3bcb5bcb8dc2f"
MODULES = ("paper_clock289", "prior_clock290", "paper_review296", "review_native302", "refill_review309")


def amount(text):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", text):
        raise argparse.ArgumentTypeError("模拟本金以元输入，最多两位小数")
    value = Decimal(text)
    if not 0 < value < 2**46:
        raise argparse.ArgumentTypeError("模拟本金须为能区分到分的正数")
    return int(value*100)


def tag(cents):
    if type(cents) is not int or not 0 < cents < 100*2**46 or int(round(cents/100*100)) != cents:
        raise ValueError("模拟本金无法精确核对至分")
    return "Impulse302_"+str(cents)+"fen"


def yuan(cents):
    return f"{cents//100}.{cents%100:02d}"


def filename(cents):
    return "QMT_Pulse105_"+tag(cents).split("_")[1]


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("源文件与已核对的版本不符 "+old)
    return text.replace(old, new)


def archive(files):
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for name, content in files.items():
            z.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    return buf.getvalue()


def strategy(cents):
    old = SOURCE.read_text(encoding="utf8")
    if sha256(old.encode()).hexdigest() != DIGEST:
        raise ValueError("V302模板已经变化，需要重新核实")
    name = filename(cents)
    value = yuan(cents)
    result = replace(old, 'NAME = "Impulse302"', f'NAME = "{tag(cents)}"')
    result = replace(result, "INITIAL_CASH = 50000.", "INITIAL_CASH = "+value)
    result = replace(result, "原105股　/　本机模拟　/　无账户连接",
                     f"原105股　/　起始 {value} 元　/　本机模拟　/　无账户连接")
    result = replace(result, "python Stragety/MyPy-Q/"+SOURCE.name+" --check",
                     "python -I -B -S "+name+".py --check")
    result = replace(result, SOURCE.stem+".md", name+".md")
    original = ast.parse(old)
    current = ast.parse(result)
    for node in ast.walk(current):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key == "NAME":
                node.value = ast.Constant("Impulse302")
            if key == "INITIAL_CASH":
                node.value = ast.Constant(50000.)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            node.value = node.value.replace(f"起始 {value} 元　/　", "")
    if ast.dump(original) != ast.dump(current):
        raise ValueError("发现非金额、目录或页面的变化")
    return result


def reviewers(cents):
    values = {n: (HERE/(n+".py")).read_text(encoding="utf8") for n in MODULES}
    value = yuan(cents)
    folder = tag(cents)
    core = values["paper_clock289"]
    for key in ("capital", "initial"):
        prefix = f's["{key}"] == '
        core = replace(core, prefix+"50000", prefix+value)
    values["paper_clock289"] = replace(core, 'Path.home()/"Impulse288"', f'Path.home()/"{folder}"')
    review = values["paper_review296"]
    review = replace(review, 'cash = old["cash"] if old else 50000.', 'cash = old["cash"] if old else '+value)
    review = replace(review, "只支持原始5万元参数", f"只支持本包{value}元参数")
    values["paper_review296"] = replace(review, 'Path.home()/"Impulse291"', f'Path.home()/"{folder}"')
    for n in MODULES[-2:]:
        values[n] = replace(values[n], 'Path.home()/"Impulse302"', f'Path.home()/"{folder}"')
    values["review_native302"] = replace(values["review_native302"], 'return dict(start=root["day"],',
                                        f'return dict(capital={value}, start=root["day"],')
    refill = replace(values["refill_review309"], 'return dict(last=previous["day"],',
                     f'return dict(capital={value}, last=previous["day"],')
    values["refill_review309"] = replace(refill, "V302 模拟账只读核对　截至",
                                          f"V302 模拟账只读核对　起始 {value} 元　截至")
    for n, text in values.items():
        compile(text, n+".py", "exec")
    main = {n+".py": values[n] for n in MODULES[:3]}
    main["__main__.py"] = values["review_native302"]
    extra = {n+".py": values[n] for n in MODULES[:4]}
    extra["__main__.py"] = values["refill_review309"]
    return archive(main), archive(extra)


def notes(cents, digest):
    base = SOURCE.with_suffix(".md").read_text(encoding="utf8")
    if not (base.count("## 在交易端观察") == base.count("## 在研究机核对") == 1):
        raise ValueError("V302使用说明结构已变")
    middle = base[base.index("## 在交易端观察"):base.index("## 在研究机核对")]
    value = yuan(cents)
    folder = tag(cents)
    middle = middle.replace("Impulse302/PAPER", folder+"/PAPER")
    middle = replace(middle, "新账按5万元空仓开始，仅为固定历史对照。", f"新账按{value}元空仓开始。")
    return f"""# 原105股V302 独立模拟　起始{value}元

原策略连续运行，持有期结束后可能直接转入新轮。首日计时不明时保留条件演练。
本包没有实盘入口，不读取实际账户。金额为假设，包名和目录名含模拟本金的整数分。
日账目录为当前用户下的 `{folder}/PAPER`。相同金额重复运行会找到相同目录。
原五万元版仍用 `Impulse302/PAPER`。不能将其他目录的日账改名接续。

## 离线自检与账本核对

解压后在当前文件夹执行。第一条只检查合成算例。其余两条使用独立Python 3.12，
在产生完整日账后核对。不能在交易端直接打开复核程序作为策略。

~~~powershell
python -I -B -S {filename(cents)}.py --check
python -I -B -S -X utf8 Review311.pyz
python -I -B -S -X utf8 Refill311.pyz
~~~

两项复核命令都可在末尾指定完整日期目录。第3日核对510300的确认边界，
第4日核对上日收盘、实际模拟买入与持仓。Refill311.pyz 加 --all 查看历史。
按账面重算不证明行情的真实性、实际可成交性或首尾记录完整性。
原始打包脚本按LF换行的SHA-256为 `{digest}`。

{middle.strip()}
"""


def build(cents):
    code = strategy(cents).encode()
    apps = reviewers(cents)
    stem = filename(cents)
    files = {stem+".py": code, stem+".md": notes(cents, sha256(code).hexdigest()).encode(),
             "Review311.pyz": apps[0], "Refill311.pyz": apps[1]}
    files["SHA256.txt"] = "".join(sha256(v).hexdigest()+"  "+k+"\n" for k, v in files.items()).encode()
    return archive(files)


def publish(folder, cents):
    path = folder/(filename(cents)+"_PAPER.zip")
    raw = build(cents)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise ValueError("目标文件已存在且内容不同，未覆盖 "+str(path))
    if path.read_bytes() != raw:
        raise ValueError("打包内容核对失败")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="原105股独立模拟打包，不连接交易账户")
    parser.add_argument("--cash", required=True, type=amount, help="模拟起始金额，单位元")
    args = parser.parse_args()
    dest = publish(OUT, args.cash)
    print(dest)
    print("独立模拟目录", tag(args.cash)+"/PAPER")
    print("SHA256", sha256(dest.read_bytes()).hexdigest())
