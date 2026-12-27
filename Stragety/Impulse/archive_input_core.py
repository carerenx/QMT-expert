"""Read only paired archives. Reference exception limited to V115. See V183.md."""
from decimal import Decimal,ROUND_HALF_UP
from hashlib import sha256
import json

from check94 import bound,check_files
from close_chain import clock_grid,read,ticks
from order_guard import guard
from paired_core import parse_pair
from quotes94 import CODES,assess_etf,load,sources
from snapshot115 import RAW,manifest
from verify106 import MORNING,CLOSE,audit
from verify110 import FOLDER
from verify112 import OUT as SECOND,verify

DAYS = ["2026-12-21","2026-12-22","2026-12-23","2026-12-24","2026-12-25"]
LIMITS = {
    DAYS[0]:("4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7",
             "89a8fec1508f0982ca9168bef88893a1598ee6bbe8bcd186a8761170ff960639"),
    DAYS[1]:("a49a1fb055ab65ae2181f27d1ec60c5c6cce477a63be5d7392c275f2a0beb7ed",
             "9ad32bcabc836b712e88269b16ac3c3007c9d5970460ecdd24ad2802d4c5eb3b")
}


def archives(day):
    guard(day in DAYS,"unsupported archive")
    if day==DAYS[0]:
        return MORNING,CLOSE,"forward98"
    if day==DAYS[1]:
        return FOLDER,SECOND,"forward107"
    return RAW,RAW,"retrospective"


def verify_inputs():
    if not __debug__:
        raise RuntimeError("assertions required")
    first = audit()
    verify()
    check_files()
    assert len(set(CODES))==len(CODES)==106 and CODES[0]=="510300"
    assert assess_etf().forced_idle.tail(2).all()
    for day in DAYS[:2]:
        folder = archives(day)[0]
        log = (folder/"requests.jsonl").read_bytes()
        assert sha256(log).hexdigest()==LIMITS[day][0]
        assert sha256((folder/"result.json").read_bytes()).hexdigest()==LIMITS[day][1]
        rows = [json.loads(line) for line in log.splitlines()]
        expected = {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in ("minute","five")}
        assert len(rows)==212 and set(expected)=={r["name"] for r in rows}
        for r in rows:
            assert r["url"]==expected[r["name"]]
            assert sha256((folder/r["name"]).read_bytes()).hexdigest()==r["sha256"]
            start = "T10:01" if day==DAYS[0] else "T10:02"
            assert day+start<=r["start"]<=r["end"]<day+"T10:05"
    assert manifest()==(RAW.parent/"manifest.json").read_bytes()
    assert sha256(manifest()).hexdigest()=="a35c55b3b57bf3545e70b2d132c1819c624264a8ecebc39a31bfcadab9d0273c"
    raw = (RAW.parent/"reconstruction.json").read_bytes()
    assert sha256(raw).hexdigest()=="eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
    last = json.loads(raw)
    assert last["source"]=="retrospective" and [r["day"] for r in last["rows"]]==DAYS[2:]
    second = json.loads((SECOND/"record.json").read_bytes())["payload"]
    return {DAYS[0]:first,DAYS[1]:second,DAYS[-1]:last}


def empty(day):
    return dict(day=day,codes=CODES,minute=240,reference=[],close=[],turnover=[],upper=[])


def seed():
    dates = [r[0] for r in load(CODES[0],"daily")][-21:]
    guard(len(dates)==21 and dates[-1]=="2026-12-18","seed dates")
    bars = [empty(day) for day in dates[1:]]
    for c in CODES:
        refs,prices,_ = bound(c,dates)
        daily = load(c,"daily")[-20:]
        cross = load(c,"cross")[-20:]
        for i,bar in enumerate(bars):
            row = daily[i]
            other = cross[i]
            guard(row[0]==other["day"]==bar["day"] and Decimal(row[3])==Decimal(other["high"]),"seed mismatch")
            volume = int(other["volume"])
            bar["reference"].append(refs[i])
            bar["close"].append(prices[i])
            bar["turnover"].append((float(row[4])-.011)*max(0,volume-100))
            bar["upper"].append((float(row[3])+.011)*(volume+100))
    return bars


def reviewed(c,day,previous,reference):
    if (c,day)==("002475",DAYS[2]):
        guard(previous==Decimal("48.75"),"unreviewed prior")
        previous = (previous-Decimal(".0598210")).quantize(Decimal(".01"),rounding=ROUND_HALF_UP)
    guard(previous==reference,"unreviewed reference")


def morning(day,previous):
    folder = archives(day)[0]
    prices = []
    for j,c in enumerate(CODES):
        minute = json.loads((folder/f"{c}_minute.json").read_bytes())
        five = json.loads((folder/f"{c}_five.json").read_bytes())
        item = parse_pair(c,day,minute,five)
        reviewed(c,day,Decimal(str(previous[j])),Decimal(str(item[0])))
        prices.append(item)
    stamp = day+"T10:00:00+08:00"
    return {k:dict(codes=CODES,complete=True,time=stamp,bar_times=[stamp]*len(CODES),
                   reference=[p[0] for p in prices],volume=[p[1] for p in prices],close=[p[i] for p in prices])
            for i,k in enumerate(("minute","five"),2)}


def closing_bars(day,previous):
    early,folder,_ = archives(day)
    out = dict(minute=empty(day),five=empty(day))
    for j,c in enumerate(CODES):
        daily = read(folder,c,"daily")
        cross = read(folder,c,"cross")
        dates = [r[0] for r in daily]
        guard(dates==sorted(set(dates)) and day in dates,"invalid daily history")
        i = dates.index(day)
        row = daily[i]
        others = [r for r in cross if r["day"]==day]
        guard(len(others)==1 and i>0 and float(daily[i-1][2])==previous[j],"stale history")
        other = others[0]
        guard(all(Decimal(row[k])==Decimal(other[n]) for k,n in enumerate(("open","close","high","low"),1)),
              "daily price conflict")
        if (c,day)==("002475",DAYS[2]):
            guard(len(row)==7 and row[6]["cqr"]==day and row[6]["djr"]==DAYS[1] and
                  Decimal(row[6]["fh_sh"])==Decimal(".600549"),"changed V115 action")
        else:
            guard(len(row)==6,"other action")
        result = ticks(folder,c,day)
        reviewed(c,day,Decimal(daily[i-1][2]),Decimal(result["prec"]))
        guard(result["data"][:31]==ticks(early,c,day)["data"][:31],"decision rows revised")
        grid = [r.split() for r in result["data"] if r[:4]<="1500" and r[:4]!="1300"]
        guard([r[0] for r in grid]==clock_grid(),"bad minute grid")
        guard(all(int(a[2])<=int(b[2]) and Decimal(a[3])<=Decimal(b[3]) for a,b in zip(grid,grid[1:])),
              "counter reversal")
        last = grid[-1]
        vol = int(last[2])*100
        amount = Decimal(last[3])
        guard(vol>0 and abs(vol-int(other["volume"]))<=100 and abs(vol-Decimal(row[5])*100)<=100,"volume")
        guard(Decimal(last[1])==Decimal(row[2]) and 0<Decimal(row[4])<=amount/vol<=Decimal(row[3]),"bad close")
        for key,px in (("minute",last[1]),("five",other["close"])):
            bar = out[key]
            bar["reference"].append(float(result["prec"]))
            bar["close"].append(float(px))
            bar["turnover"].append(float(amount))
            bar["upper"].append(float(amount))
    return out
