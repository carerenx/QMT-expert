"""Exact price and adjacent cumulative-counter deltas. Only morning quotes. V201.md."""
from datetime import datetime,timedelta,timezone
from decimal import Decimal,ROUND_CEILING,ROUND_FLOOR
from order_guard import guard

ZONE = timezone(timedelta(hours=8))


def instant(day,index):
    guard(type(index) is int and 0<=index<=120,"outside morning")
    t = datetime.fromisoformat(day+"T09:30:00+08:00")
    guard(day==t.date().isoformat() and day>="2020-01-01" and t.weekday()<5,"bad session")
    return t+timedelta(minutes=index)


def select(archive,code,day):
    key = ("sh" if code[0] in "56" else "sz")+code
    guard(type(archive["code"]) is int and archive["code"]==0,"upstream unavailable")
    records = [item for item in archive["data"][key]["data"] if item["date"]==day.replace("-","")]
    guard(len(records)==1,"missing or duplicate session")
    return records[0]


def snap(record,day,index):
    guard(record["date"]==day.replace("-","") and type(index) is int and 1<=index<=120,"invalid quote day or label")
    data = record["data"]
    guard(isinstance(data,list) and len(data)>index,"incomplete response")
    guard(all(type(r) is str and r.split() for r in data),"bad data")
    stamps = [r.split()[0] for r in data]
    guard(stamps[:index+1]==[instant(day,j).strftime("%H%M") for j in range(index+1)]
          and not set(stamps[:index+1]).intersection(stamps[index+1:]),"wrong minute sequence")
    guard(type(record["prec"]) is str,"bad reference")
    ref = Decimal(record["prec"])
    guard(ref.is_finite() and ref>0,"invalid reference")
    previous = 0
    total = Decimal(0)
    for row in data[:index+1]:
        fields = row.split()
        guard(len(fields)==4 and fields[2].isascii() and fields[2].isdigit(),"bad row")
        price = Decimal(fields[1])
        hands = int(fields[2])
        amount = Decimal(fields[3])
        guard(price.is_finite() and price>0 and amount.is_finite() and previous<=hands and total<=amount,
              "invalid price or counter reversal")
        volume = (hands-previous)*100
        flow = amount-total
        previous = hands
        total = amount
    return dict(label=stamps[index],reference=ref,close=price,volume=volume,turnover=flow,
                cumulative_volume=previous*100,cumulative_amount=total)


def limits(row):
    px = row["close"]
    ref = row["reference"]
    lots = row["volume"]//10000
    buy = min(px*Decimal("1.01"),ref*Decimal("1.095")).quantize(Decimal(".01"),rounding=ROUND_FLOOR)
    sell = max(px*Decimal(".99"),ref*Decimal(".905")).quantize(Decimal(".01"),rounding=ROUND_CEILING)
    return dict(buy=buy,sell=sell,lots=lots)
