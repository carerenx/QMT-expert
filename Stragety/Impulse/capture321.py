# -*- coding: utf-8 -*-
# python Stragety/Impulse/capture321.py  仅清点本地缓存，见V321.md。
# python Stragety/Impulse/capture321.py --fetch  只为缺少的38股子集获取腾讯2026未复权日线，不覆盖存档。
import argparse
import csv
from datetime import datetime, timezone, timedelta
from pathlib import Path
from time import sleep
import json
import urllib.parse
import urllib.request
import urllib.error

home=Path("output/impulse/v321/tx")


def get(c):
    path=home/(c+'.json')
    sym=('sh' if c.startswith('6') else 'sz')+c
    if path.exists():
        return
    query=urllib.parse.urlencode(dict(_var="kline_day",param=sym+",day,2026-01-01,2026-12-31,320,"))
    url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+query
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"})
    with urllib.request.urlopen(req,timeout=12) as r:
        blob=r.read()
    data=json.loads(blob[blob.index(b"{"):].rstrip(b"; \n\r"))["data"][sym]['day']
    clean=[row[:6] for row in data if "2026-01-01"<=row[0]<="2026-12-31"]
    assert len(clean)>100 and clean[-1][0]=="2026-12-31" and len({r[0] for r in clean})==len(clean)
    out=dict(source=url,date=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),ticker=c,rows=clean)
    with path.open("x", encoding="utf8") as output:
        json.dump(out,output,separators=(",",":"))
    print(c,len(clean),clean[0][0],clean[-1][0],flush=True)


def targets():
    base = Path(__file__).resolve().parent
    with (base/"original105.csv").open(encoding="utf-8-sig") as f:
        a = {r["code"] for r in csv.DictReader(f)}
    with (base/"V210_pools.csv").open(encoding="utf-8-sig") as f:
        b = {r["combined"] for r in csv.DictReader(f)}
    codes = sorted((b-a) | {"002601"})
    assert len(codes) == 38 and all(len(c) == 6 and c.isdigit() for c in codes)
    return codes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        home.mkdir(parents=True, exist_ok=True)
        for c in targets():
            if not (home/(c+".json")).exists():
                sleep(.9)
                try:
                    get(c)
                except (OSError, ValueError, KeyError) as exc:
                    print(c, type(exc).__name__, str(exc)[:100])
                    if isinstance(exc, urllib.error.HTTPError) and exc.code in (403, 429):
                        break
    missing = [c for c in targets() if not (home/(c+".json")).exists()]
    print("missing", len(missing), missing)
    if missing:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
