# -*- coding: utf-8 -*-
"""Offline conversion and independent range check for archived Tencent qt arrays. V270.md."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json

from counter_quote_core import limits, select, snap
from observation_core import require
from quotes94 import sources


def positive_price(x, allow_zero=False):
    value = Decimal(str(x))
    require(value.is_finite() and (value > 0 or (allow_zero and value == 0)), "bad price")
    cents = value * 100
    require(cents == cents.to_integral_value(), "not whole cents")
    return int(cents)


def count(x):
    require(isinstance(x, str) and x.isascii() and x.isdigit(), "bad counter")
    return int(x)


def levels(data, start, step):
    prices = []
    volumes = []
    for i in range(start, start+10, 2):
        price = positive_price(data[i], True)
        volume = count(data[i+1])
        require(bool(price) == bool(volume), "price/size inconsistent")
        if prices and price:
            require(prices[-1] and step*(price-prices[-1]) > 0, "bad depth order")
        prices.append(price)
        volumes.append(volume)
    return prices, volumes


def point(session, day, label):
    if label < 1200:
        k = (label//100)*60 + label%100 - 570
        return snap(session, day, k)
    require(label in (1334, 1335, 1336), "unplanned afternoon")
    lines = [line.split() for line in session["data"] if line[:4] in (str(label-1), str(label))]
    require(len(lines) == 2 and [x[0] for x in lines] == [str(label-1), str(label)]
            and all(len(x) == 4 for x in lines), "bad afternoon label")
    price = Decimal(lines[1][1])
    total = count(lines[1][2])
    volume = total - count(lines[0][2])
    amount = Decimal(lines[1][3]) - Decimal(lines[0][3])
    require(price.is_finite() and price > 0 and volume >= 0 and amount.is_finite() and amount >= 0,
            "bad afternoon fields")
    return dict(close=price, reference=Decimal(session["prec"]), volume=volume*100,
                turnover=amount, cumulative_volume=total*100)


def decode(raw, code, day, label):
    symbol = ("sh" if code.startswith("6") else "sz")+code
    session = select(raw, code, day)
    value = point(session, day, label)
    tick = raw["data"][symbol]["qt"][symbol]
    require(isinstance(tick, list) and len(tick) > 36 and tick[2] == code, "qt identity")
    last = positive_price(tick[3])
    ref = positive_price(tick[4])
    require(ref == positive_price(value["reference"]), "reference conflict")
    volume = count(tick[6])
    require(volume == count(tick[36]), "duplicate volume conflict")
    triplet = tick[35].split("/")
    require(len(triplet) == 3 and positive_price(triplet[0]) == last and count(triplet[1]) == volume,
            "last/volume conflict")
    require(volume*100 >= value["cumulative_volume"], "quote volume behind closed minute")
    bids = levels(tick, 9, -1)
    asks = levels(tick, 19, 1)
    bid = bids[0][0]
    ask = asks[0][0]
    require(not (bid and ask) or bid < ask, "crossed or locked book")
    require(len(tick[30]) == 14 and tick[30].isascii() and tick[30].isdigit(), "bad time format")
    moment = datetime.strptime(tick[30], "%Y%m%d%H%M%S")
    require(moment.date().isoformat() == day and moment.strftime("%Y%m%d%H%M%S") == tick[30], "wrong day")
    converted = dict(timetag=moment.strftime("%Y%m%d %H:%M:%S"), lastPrice=last/100, lastClose=ref/100,
                     volume=volume, bidPrice=[n/100 for n in bids[0]], bidVol=bids[1],
                     askPrice=[n/100 for n in asks[0]], askVol=asks[1])
    return value, converted, moment


def depth(tick, side, limit):
    require(side in (1, -1) and type(limit) is int and limit > 0, "bad side or limit")
    counter = "ask" if side > 0 else "bid"
    prices = tick[counter+"Price"]
    volumes = tick[counter+"Vol"]
    require(len(prices) == len(volumes) == 5, "incomplete depth")
    return sum(qty for price, qty in zip(prices, volumes)
               if price and side*(limit-positive_price(price)) >= 0)


def evaluate(q, raw, code, day, label, end):
    decoded = decode(raw, code, day, label)
    value = decoded[0]
    tick = decoded[1]
    when = decoded[2]
    age = (end - when).total_seconds()
    valid = 0 <= age and end.replace(second=0, microsecond=0) == when.replace(second=0, microsecond=0)
    result = dict(status="ok" if valid else ("future" if age < 0 else "prior"), lag=age,
                  tag=when.strftime("%H:%M:%S"), lots=value["volume"]//10000)
    quote = dict(close=float(value["close"]), ref=float(value["reference"]), volume=value["volume"])
    for side in [1, -1]:
        name = "buy" if side > 0 else "sell"
        row = q.book_row(tick, quote, end, side)
        require(row["status"] == ("ok" if valid else "time"), "native timestamp mismatch")
        if not valid:
            continue
        counter = "ask" if side > 0 else "bid"
        own = "bid" if side > 0 else "ask"
        price = tick[counter+"Price"][0]
        fallback = tick["lastPrice"] if tick["volume"] else tick["lastClose"]
        base = positive_price(price or tick[own+"Price"][0] or fallback)
        edge = (Decimal(base)*(Decimal("1.02") if side > 0 else Decimal(".98"))).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP)
        bound = max(int(edge), base+10) if side > 0 else max(1, min(int(edge), base-10))
        limit = positive_price(limits(value)[name])
        margin = side * (bound-limit)
        require((row["base"], row["limit"], row["edge"], row["margin"]) == (base, limit, bound, margin),
                "native price mismatch")
        result[name+"_margin"] = margin
        result[name+"_limit"] = limit
        result[name+"_top"] = int(tick[counter+"Vol"][0])
        result[name+"_reaches"] = int(bool(price) and side*(limit-positive_price(price)) >= 0)
        result[name+"_thin"] = int(result[name+"_top"] < result["lots"])
        available = depth(tick, side, limit)
        result[name+"_depth"] = available
        result[name+"_short"] = int(available < result["lots"])
        result[name+"_enough"] = int(margin >= 0 and 0 < result["lots"] <= available)
    return result


def read_one(q, folder, row, code, day, clock, label, suffix):
    start = datetime.fromisoformat(row["start"])
    end = datetime.fromisoformat(row["end"])
    require(start.utcoffset() == end.utcoffset() == timedelta(hours=8) and start <= end
            and start.date().isoformat() == end.date().isoformat() == day
            and int(start.strftime("%H%M")) == int(end.strftime("%H%M")) == clock, "request clock mismatch")
    require(row["url"] == sources(code)["minute"] and row.get("code", code) == code and "error" not in row,
            "request identity mismatch")
    blob = (folder/(code+suffix)).read_bytes()
    require(sha256(blob).hexdigest() == row["sha256"], "changed minute response")
    entry = dict(day=day, clock=clock, label=label, code=code, venue="SH" if code.startswith("6") else "SZ",
                 end=end.isoformat(), reason="")
    try:
        entry.update(evaluate(q, json.loads(blob), code, day, label, end.replace(tzinfo=None)))
    except Exception as exc:
        entry.update(status="invalid", reason=str(exc))
    return entry
