# -*- coding: utf-8 -*-
# python Stragety/Impulse/inputs318.py  只读本机V64缓存，生成供replay318.py使用的行情包。
# 固定原105与510300，核对未复权分钟、日参考价和除权信息。离线、不下单。见V318.md。
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path
import tempfile
from zipfile import ZipFile
from zipfile import ZipInfo
from zipfile import ZIP_DEFLATED

import numpy as np
import pandas as pd

import main_data as data
from historical_core import audit_one
from selection_core import assemble_pool
from selection_core import calendar


HERE = Path(__file__).resolve().parent
OUT = data.ROOT / "v318"
PACK = OUT / "market318.zip"
INDEX = HERE / "V318_inputs.csv"
COUNT = 1437
WIDTH = 241 * 6 + 3


def require(value, message):
    if not value:
        raise ValueError(message)


def universe():
    with (HERE / "original105.csv").open(encoding="utf-8-sig") as stream:
        codes = sorted(row["code"] for row in csv.DictReader(stream))
    digest = sha256(" ".join(codes).encode()).hexdigest()
    require(len(set(codes)) == 105 and digest ==
            "4c05075ac19f727ee34efebcf188b0dd0a3b1492aa2686728d2d0d8e479faa70", "原名单变化")
    return ["510300"] + codes


def entries():
    return ["days.txt"] + [code + ".f64" for code in universe()]


def record(name, blob):
    return dict(filename=name, bytes=str(len(blob)), sha256=sha256(blob).hexdigest())


def write(archive, name, blob, rows):
    info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
    archive.writestr(info, blob, compress_type=ZIP_DEFLATED, compresslevel=1)
    rows.append(record(name, blob))


def validate(code, array):
    require(array.shape == (COUNT, WIDTH) and np.isfinite(array).all(), code + " 维度或非有限值")
    bars = array[:, :-3].reshape(COUNT, 241, 6)
    require((bars[:, :, 2] > 0).all() and (bars[:, :, 4:] >= 0).all(), code + " 价格或量额")
    for k in (0, 3):
        require((bars[:, :, 2] <= bars[:, :, k]).all() and
                (bars[:, :, k] <= bars[:, :, 1]).all(), code + " 高低价")
    ref = array[:, -3]
    split = array[:, -2]
    div = array[:, -1]
    require((ref > 0).all() and (split >= 1).all() and (div >= 0).all(), code + " 权益数据")
    gross = div if code == "510300" else div / .8
    expected = (bars[:-1, -1, 3] - gross[1:]) / split[1:]
    require(np.allclose(ref[1:], expected, rtol=0, atol=1e-8), code + " 昨收与权益不符")
    return bars


def extract(code, full, index, days):
    folder = data.OUT / "raw"
    source = data.OUT / "data" if code == "510300" else folder
    old = data.RAW
    try:
        result = audit_one(code, folder, full, index)
        values = result[0]
        info = result[1]
    finally:
        data.RAW = old
    require(info["days"] == COUNT and not info["reason"], code + " 覆盖不足")
    raw = pd.read_parquet(source / (code + ".pq"), filters=[
        ("timestamp", ">=", days[0]), ("timestamp", "<", days[-1] + pd.Timedelta(days=1))])
    bars = data.check(raw.set_index("timestamp"), code, index)
    require(np.array_equal(bars[:, :115], values["bars"]) and
            np.array_equal(bars[:, -1, 3], values["close"]) and
            np.allclose(bars[:, :, 5].sum(axis=1), values["amount"], rtol=1e-12, atol=1e-5),
            code + " 重读不一致")
    array = np.empty((COUNT, WIDTH), dtype="<f8")
    array[:, :-3] = bars.reshape(COUNT, -1)
    for k, field in enumerate(("reference", "split", "div")):
        array[:, -3+k] = values[field]
    validate(code, array)
    return array.tobytes()


def build():
    require(__debug__, "请勿关闭断言")
    full = calendar()
    days = full[full >= "2020-09-01"]
    require(len(days) == COUNT and days[-1] == pd.Timestamp("2026-08-06"), "日历不符")
    index = data.times(full)[-241*COUNT:]
    rows = []
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        staging = Path(temp) / PACK.name
        with ZipFile(staging, "w") as archive:
            write(archive, "days.txt", ("\n".join(days.strftime("%Y%m%d"))+"\n").encode(), rows)
            for number, code in enumerate(universe(), 1):
                write(archive, code + ".f64", extract(code, full, index, days), rows)
                if number % 20 == 0:
                    print("verified", number, flush=True)
        output = StringIO()
        writer = csv.DictWriter(output, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        manifest = output.getvalue()
        if INDEX.exists():
            require(INDEX.read_text(encoding="utf8") == manifest, "输入与已归档核验值不同")
        with ZipFile(staging) as archive:
            verify_index(archive, rows)
            for row in rows:
                checked(archive, row)
        staging.replace(PACK)
        (OUT / "inputs.csv").write_bytes(manifest.encode())
    print("verified", COUNT, "sessions x 106 x 241", PACK.stat().st_size, "bytes")


def verify_index(archive, rows):
    expected = entries()
    require([r["filename"] for r in rows] == expected == archive.namelist(), "行情包清单变化")
    for info in archive.infolist():
        size = COUNT * (9 if info.filename == "days.txt" else WIDTH * 8)
        require(info.file_size == size, "文件大小变化 " + info.filename)


def checked(archive, row):
    blob = archive.read(row["filename"])
    require(record(row["filename"], blob) == row, "行情校验失败 " + row["filename"])
    return blob


def load(path):
    require(__debug__, "请勿关闭断言")
    with INDEX.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    marks = {}
    cache = {}
    with ZipFile(path) as archive:
        verify_index(archive, rows)
        dates = checked(archive, rows[0]).decode("ascii").splitlines()
        days = pd.DatetimeIndex(pd.to_datetime(dates, format="%Y%m%d"))
        require(len(days) == COUNT and days.is_unique and days.is_monotonic_increasing and
                dates[0] == "20200901" and dates[-1] == "20260806", "日历变化")
        for row in rows[1:]:
            code = row["filename"][:6]
            array = np.frombuffer(checked(archive, row), dtype="<f8").reshape(COUNT, WIDTH)
            bars = validate(code, array)
            if code == "510300":
                fund = bars.copy()
            marks[code] = dict(price=bars[:, :, 3].copy(), traded=bars[:, :, 4] > 0)
            cache[code] = dict(bars=bars[:, :115].copy(), close=bars[:, -1, 3].copy(),
                               amount=bars[:, :, 5].sum(axis=1), reference=array[:, -3].copy(),
                               split=array[:, -2].copy(), div=array[:, -1].copy())
    market = assemble_pool("original", universe()[1:], cache, days)
    return market, fund, marks


if __name__ == "__main__":
    build()
