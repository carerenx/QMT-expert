# 离线核验 python Stragety/Impulse/Impulse_v201_freshness.py。无交易及采集，见V201.md。
# 核对腾讯分时接收时对应分钟及前两分钟，与同日收盘存档比较。压力容量取分钟量1%按整百股，
# 买卖限价取价格上下1%并受参考价上下9.5%约束。只诊断V193报价时点风险，不推算成交。
from datetime import datetime
import json
from math import ceil,floor
import pandas as pd
from archive_input_core import DAYS,archives,verify_inputs
from close_chain import ticks
from counter_quote_core import ZONE,instant,snap,limits
from main_data import ROOT
from quotes94 import CODES

OUT = ROOT/"v201"


def compare(day,code,record,final,received,lag):
    elapsed = (received-instant(day,0)).total_seconds()
    index = int(elapsed//60)-lag
    old = snap(record,day,index)
    new = snap(final,day,index)
    distance = (received-instant(day,index)).total_seconds()
    assert 60*lag<=distance<60*(lag+1) and old["reference"]==new["reference"]
    result = dict(day=day,code=code,stock=code!="510300",received=received.isoformat(),
                  lag=lag,minute=index,age=distance,**old)
    for key in ("close","volume","turnover","cumulative_volume","cumulative_amount"):
        result["end_"+key] = new[key]
        result["diff_"+key] = old[key]!=new[key]
    if code!="510300":
        for name,quote in (("",old),("end_",new)):
            rule = limits(quote)
            price = float(quote["close"])
            ref = float(quote["reference"])
            assert rule["lots"]==int(quote["volume"]*.01)//100
            assert float(rule["buy"])==floor(min(price*1.01,ref*1.095)*100+1e-8)/100
            assert float(rule["sell"])==ceil(max(price*.99,ref*.905)*100-1e-8)/100
            for key,value in rule.items():
                result[name+key] = value
        for key in ("lots","buy","sell"):
            result["diff_"+key] = result[key]!=result["end_"+key]
        result["one_lot"] = (result["lots"]>0)!=(result["end_lots"]>0)
    return result


def run():
    verify_inputs()
    selections = pd.read_csv(ROOT/"v184/cases.csv",index_col=["day","mode"])
    rows = []
    for day in DAYS[:2]:
        morning,close,_ = archives(day)
        entries = [json.loads(raw) for raw in (morning/"requests.jsonl").read_bytes().splitlines()]
        stamps = {item["name"]:datetime.fromisoformat(item["end"]) for item in entries}
        assert len(stamps)==212
        for code in CODES:
            received = stamps[code+"_minute.json"]
            assert received.tzinfo==ZONE and received.date().isoformat()==day
            record = ticks(morning,code,day)
            final = ticks(close,code,day)
            for lag in range(3):
                row = compare(day,code,record,final,received,lag)
                for mode in ("dip","jump"):
                    row[mode] = code in selections.at[(day,mode),"targets"].split()
                rows.append(row)
    frame = pd.DataFrame(rows)
    assert len(frame)==636 and not frame.duplicated(["day","code","lag"]).any()
    assert frame[frame.label=="1000"][["diff_close","diff_volume","diff_turnover"]].eq(False).all().all()
    assert len(frame[frame.label=="1000"])==212
    return frame


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    frame = run()
    OUT.mkdir(exist_ok=True,parents=True)
    frame.to_csv(OUT/"quotes.csv",index=False)
    cols = ["diff_close","diff_volume","diff_turnover","diff_buy","diff_sell","diff_lots","one_lot"]
    counts = frame[frame.stock].groupby(["day","lag"])[cols].sum()
    counts.to_csv(OUT/"changes.csv")
    print(counts.to_string())
