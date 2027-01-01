# -*- coding: utf-8 -*-
# python Stragety/Impulse/grab326.py  清点510300本机存档。显式添加 --fetch 才获取未存档的新浪半小时线。
# 定日资料核查，限2026年，保留时间和校验值。见V326.md。无实时任务，不交易。
import argparse
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from hashlib import sha256
import json
from pathlib import Path
import urllib.parse
import urllib.request


BASE = Path(__file__).resolve().parents[2]/"output/impulse"
ETF = "510300"
SITE = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"


def url(code):
    assert len(code) == 6 and code.isdigit()
    prefix = "sh" if code[0] in "56" else "sz"
    query = urllib.parse.urlencode(dict(symbol=prefix+code, scale=30, ma="no", datalen=1970))
    return SITE+"?"+query


def capture(code, folder):
    destination = folder/(code+".json")
    if destination.exists():
        return
    request = urllib.request.Request(url(code), headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn/"})
    with urllib.request.urlopen(request, timeout=16) as response:
        blob = response.read()
    from_time = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    rows = json.loads(blob)
    if not isinstance(rows, list) or not rows:
        raise ValueError("无有效记录 "+code)
    assert all("2020-01-01" <= r["day"][:10] <= "2026-12-31" for r in rows)
    record = dict(code=code, url=url(code), captured=from_time, sha256=sha256(blob).hexdigest(), body=blob.decode("utf8"))
    folder.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False, separators=(",", ":"))


def read(code, folder):
    record = json.loads((folder/(code+".json")).read_bytes())
    assert record["code"] == code and record["url"] == url(code)
    assert sha256(record["body"].encode()).hexdigest() == record["sha256"]
    meta = {key: record[key] for key in ("code", "captured", "sha256")}
    return [r for r in json.loads(record["body"]) if r["day"].startswith("2026-")], meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    directory = BASE/"v326/raw"
    if args.fetch:
        capture(ETF, directory)
    items = read(ETF, directory)
    print(items[1], len(items[0]), items[0][0]["day"], items[0][-1]["day"])
