# 离线复核：python Stragety/Impulse/quotes94.py。显式追加 fetch 获取免费公开样本，见 V94.md。
# 原105股与510300。只用于时间、收盘和量额核对，不交易，不生成委托。
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/"output/impulse/v94"
RAW = OUT/"raw"
CODES = ["510300"]+pd.read_csv(HERE/"original105.csv",dtype=str).code.tolist()
DATES = pd.date_range("2026-12-14","2026-12-18").strftime("%Y%m%d").tolist()


def sources(code):
    sym = ("sh" if code.startswith(("5","6")) else "sz")+code
    t = "https://web.ifzq.gtimg.cn/appstock/app/"
    s = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol="
    return {"minute":t+"day/query?code="+sym,
            "daily":t+"fqkline/get?param="+sym+",day,,,90,",
            "cross":s+sym+"&scale=240&ma=no&datalen=90",
            "five":s+sym+"&scale=5&ma=no&datalen="+("1600" if code=="510300" else "300")}


def collect(code):
    for kind,url in sources(code).items():
        p = RAW/f"{code}_{kind}.json"
        if p.exists():
            continue
        try:
            with urllib.request.urlopen(url,timeout=12) as handle:
                result = handle.read()
            if not json.loads(result):
                raise ValueError("empty")
            tmp = p.with_suffix(".part")
            tmp.write_bytes(result)
            tmp.replace(p)
        except Exception as exc:
            print(code,kind,str(exc)[:120],flush=True)
        time.sleep(.28)


if __name__=="__main__" and "fetch" in sys.argv:
    if pd.Timestamp.now(tz="UTC+08:00").strftime("%Y%m%d")!="20261221":
        raise ValueError("fixed sample requires archived 2026-12-21 files")
    RAW.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        for i in pool.map(collect,CODES):
            pass
    print(len(list(RAW.glob("*.json"))),flush=True)


def validate_snapshot():
    files = sorted(RAW.glob("*.json"))
    assert len(files)==424
    combined = b"".join(f.name.encode()+hashlib.sha256(f.read_bytes()).digest() for f in files)
    assert hashlib.sha256(combined).hexdigest()=="3f94e66cb1b0ce365045bb57bd70e642475edb046b615d64af51d2af8bd133f8", "sample changed"


def load(code,kind):
    payload = json.loads((RAW/f"{code}_{kind}.json").read_bytes())
    if kind in ("minute","daily"):
        sym = ("sh" if code.startswith(("5","6")) else "sz")+code
        assert payload["code"]==0 and sym in payload["data"]
        return payload["data"][sym]["data" if kind=="minute" else "day"]
    return payload


def stamps(start):
    return pd.date_range("2026-12-14 "+start,periods=121,freq="min").strftime("%H%M").tolist()


def audit(code):
    daily = {x[0]:x for x in load(code,"daily")}
    cross = {x["day"]:x for x in load(code,"cross")}
    five = {x["day"]:x for x in load(code,"five")}
    expected = stamps("09:30")+stamps("13:00")
    rows = []
    for day in load(code,"minute"):
        date = pd.Timestamp(day["date"]).date().isoformat()
        d = daily[date]
        s = cross[date]
        q = [r.split() for r in day["data"]]
        core = [x for x in q if x[0]<="1500"]
        bytime = {r[0]:r for r in core}
        assert all(k in bytime for k in ["0959","1000","1500"])
        price = float(bytime["1000"][1])
        close = float(bytime["1500"][1])
        v = int(bytime["1500"][2])*100
        volume = int(bytime["1000"][2])-int(bytime["0959"][2])
        near = five[date+" 10:00:00"]
        series = [r for r in core if r[0]!="1300"]
        monotone = all(int(a[2])<=int(b[2]) and float(a[3])<=float(b[3]) for a,b in zip(series,series[1:]))
        matched = sum(float(bytime[t][1])==float(five[date+" "+t[:2]+":"+t[2:]+":00"]["close"])
                      for t in expected[5:121:5]+expected[126::5])
        rows.append(dict(code=code,date=date,grid=([r[0] for r in core]==expected),
                         midday_equal=bytime["1130"][1:]==bytime["1300"][1:],extra=len(q)-len(core),
                         monotone=monotone,close_ok=close==float(d[2])==float(s["close"]),
                         vol_diff=v-int(s["volume"]),daily_vol_diff=v-round(float(d[5])*100),
                         vol10_lots=volume,prec=float(day["prec"]),px10=price,other10=float(near["close"]),
                         gap=round(price-float(near["close"]),6),matched=matched,
                         in_range=float(near["low"])<=price<=float(near["high"])))
    assert sorted(x["date"].replace("-","") for x in rows)==DATES
    return rows


def assess_etf():
    code = "510300"
    daily = {x[0]:x for x in load(code,"daily")}
    cross = {x["day"]:x for x in load(code,"cross")}
    five = {x["day"]:x for x in load(code,"five")}
    days = sorted(daily)
    assert days[-23:]==sorted(cross)[-23:]
    assert all(float(daily[d][2])==float(cross[d]["close"]) and len(daily[d])==6 for d in days[-23:])
    minute = {pd.Timestamp(x["date"]).date().isoformat():x for x in load(code,"minute")}
    remaining = set(range(12))
    records = []
    for i in range(len(days)-13,len(days)):
        date = days[i]
        assert len([d for d in five if d.startswith(date)])==48
        bar = five[date+" 10:00:00"]
        lo = float(bar["low"])
        hi = float(bar["high"])
        assert int(bar["volume"])>0 and float(five[date+" 15:00:00"]["close"])==float(daily[date][2])
        if date in minute:
            assert float(minute[date]["prec"])==float(daily[days[i-1]][2])
            px = float(next(r.split()[1] for r in minute[date]["data"] if r.startswith("1000 ")))
            lo = min(lo,px)
            hi = max(hi,px)
        low_move = lo/float(daily[days[i-10]][2])-1
        high_move = hi/float(daily[days[i-3]][2])-1
        possible = low_move<-.04 or high_move>.025
        before = remaining
        remaining = {max(0,v-1) for v in before}
        if possible and 0 in before:
            remaining.update([2,11])
        records.append(dict(day=date,low_move=low_move,high_move=high_move,possible=possible,
                            forced_idle=before=={0} and not possible,max_remaining=max(remaining)))
    return pd.DataFrame(records)


if __name__=="__main__":
    validate_snapshot()
    assert len(set(CODES))==106
    manifest = []
    rows = []
    for code in CODES:
        for kind,url in sources(code).items():
            p = RAW/f"{code}_{kind}.json"
            manifest.append(dict(code=code,kind=kind,url=url,acquired=pd.Timestamp.fromtimestamp(p.stat().st_mtime),
                                 sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        rows.extend(audit(code))
    pd.DataFrame(manifest).to_csv(OUT/"manifest.csv",index=False)
    f = pd.DataFrame(rows)
    f.to_csv(OUT/"cross.csv",index=False)
    print(f[["grid","midday_equal","monotone","close_ok","matched","in_range"]].sum())
    print("10:00 match",f.gap.eq(0).sum(),"max gap",f.gap.abs().max(),"volume diff >100",f.vol_diff.abs().gt(100).sum(),
          "zero volume",f.vol10_lots.eq(0).sum())
    print(f[f.code=="510300"][["date","px10","other10","gap"]].to_string(index=False))
    signal = assess_etf()
    signal.to_csv(OUT/"etf.csv",index=False)
    print(signal.tail(4))
