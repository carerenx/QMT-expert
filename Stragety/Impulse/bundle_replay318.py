# -*- coding: utf-8 -*-
# python Stragety/Impulse/bundle_replay318.py  将已核验行情包与离线重放代码打成一个本地包。
# 仅限本机离线复现，不打包旧日账，不发送文件。输入、环境和复现命令见V318.md。
import csv
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from zipfile import ZIP_DEFLATED

from inputs318 import INDEX
from inputs318 import OUT
from inputs318 import PACK
from inputs318 import checked
from inputs318 import require
from inputs318 import verify_index


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = HERE / "V318_files.csv"
GUIDE = """V318 仅供本地历史重放，含行情，请勿发布或上传本包。
在短路径空目录解压，用独立 Python 3.12 及已安装的依赖执行
python -B -X utf8 Stragety/Impulse/replay318.py
每次生成独立的 output/impulse/v318/replay_*。仅当输出 PASS 且三个 CSV 均已写出才完成。
新账仅作离线核算。首轮与连续模拟分目录，各自包含程序、复核、日账和页面。
该历史已参与研究。模拟成交、公司行动和费用为历史研究口径。未检验新时段或真实成交。
"""
ENVIRONMENT = "numpy==2.3.5\npandas==3.0.1\npyarrow==26.0.1\nnumba==0.68.1\nllvmlite==0.50.0\n"


def content():
    result = {}
    with FILES.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            name = row["file"]
            path = (ROOT / name).resolve()
            require(path.parent in (HERE, HERE.parent / "MyPy-Q") and
                    path.relative_to(ROOT).as_posix() == name and path.suffix in (".py", ".md", ".csv")
                    and name not in result, "清单路径有误 " + name)
            data = path.read_bytes().replace(b"\r\n", b"\n")
            require(sha256(data).hexdigest() == row["sha256"], "代码或对照表变化 " + name)
            result[name] = data
    result[FILES.relative_to(ROOT).as_posix()] = FILES.read_bytes().replace(b"\r\n", b"\n")
    result["README.txt"] = GUIDE.encode()
    result["requirements.txt"] = ENVIRONMENT.encode()
    return result


def publish():
    files = content()
    destination = OUT / "V318_LOCAL_ONLY.zip"
    with INDEX.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with PACK.open("rb") as stream, TemporaryDirectory(dir=OUT) as temp:
        with ZipFile(stream) as market:
            verify_index(market, rows)
            for row in rows:
                checked(market, row)
        stream.seek(0)
        package = Path(temp) / destination.name
        with ZipFile(package, "w") as result:
            for name, raw in files.items():
                result.writestr(name, raw, compress_type=ZIP_DEFLATED)
            with result.open(PACK.relative_to(ROOT).as_posix(), "w") as target:
                shutil.copyfileobj(stream, target, length=1024*1024)
        with ZipFile(package) as archive:
            require(archive.testzip() is None, "压缩包校验错误")
        package.replace(destination)
    print("local only", destination, destination.stat().st_size)


if __name__ == "__main__":
    publish()
