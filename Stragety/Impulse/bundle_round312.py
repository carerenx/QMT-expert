# -*- coding: utf-8 -*-
# python -I -B -S -X utf8 Stragety/Impulse/bundle_round312.py --cash 30000.00。V312.md。
# 按整分金额打包单轮PAPER模拟和只读核对。无行情或交易调用。
import argparse
from hashlib import sha256
from pathlib import Path
import sys


if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_bundle311 import MODULES, amount, archive, replace, tag as money_tag, yuan


HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/"output"/"impulse"/"v312"
SOURCE = HERE.parent/"MyPy-Q"/"QMT_宽基脉冲_v312_确认首轮模拟.py"
DIGEST = "77a47fc977d827f40e26b3550945ab8ef464350770438bf01ebccfb0529fddff"


def tag(cents):
    return "Impulse312_"+money_tag(cents).split("_")[-1]


def filename(cents):
    return "QMT_First105_"+tag(cents).split("_")[-1]


def strategy(cents):
    name = filename(cents)
    base = SOURCE.read_text(encoding="utf8")
    if sha256(base.encode()).hexdigest() != DIGEST:
        raise ValueError("单轮模拟版本已变，需重新核实")
    text = replace(base, "CAPITAL_FEN = 5000000", "CAPITAL_FEN = "+str(cents))
    text = replace(text, "python Stragety/MyPy-Q/"+SOURCE.name, "python -I -B -S -X utf8 "+name+".py")
    text = replace(text, SOURCE.stem+".md", name+".md")
    compile(text, name+".py", "exec")
    return text


def build(cents):
    name = filename(cents)
    source = strategy(cents)
    notes = SOURCE.with_suffix(".md").read_text(encoding="utf8")
    notes = replace(notes, "初始50000.00元", "初始"+yuan(cents)+"元")
    notes = replace(notes, "Impulse312_5000000fen", tag(cents))
    notes = replace(notes, "在仓库根目录", "解压后在当前文件夹")
    notes = replace(notes, "Stragety/MyPy-Q/"+SOURCE.name, name+".py")
    notes = replace(notes, "python -X utf8 Stragety/Impulse/review_round312.py",
                    "python -I -B -S -X utf8 Review312.pyz")
    modules = {n+".py": (HERE/(n+".py")).read_text(encoding="utf8") for n in MODULES}
    review = (HERE/"review_round312.py").read_text(encoding="utf8")
    modules["__main__.py"] = replace(review, "CAPITAL_FEN = 5000000", "CAPITAL_FEN = "+str(cents))
    for key, text in modules.items():
        compile(text, key, "exec")
    files = {name+".py": source.encode(), name+".md": notes.encode(), "Review312.pyz": archive(modules)}
    files["SHA256.txt"] = "".join(sha256(v).hexdigest()+"  "+k+"\n" for k, v in files.items()).encode()
    return archive(files)


def publish(folder, cents):
    raw = build(cents)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/(filename(cents)+"_PAPER.zip")
    try:
        with path.open("xb") as f:
            f.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise ValueError("同名文件内容不同，已保留原件")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="只生成单轮模拟包，金额按元")
    parser.add_argument("--cash", required=True, type=amount)
    output = publish(OUT, parser.parse_args().cash)
    print(output, sha256(output.read_bytes()).hexdigest())
