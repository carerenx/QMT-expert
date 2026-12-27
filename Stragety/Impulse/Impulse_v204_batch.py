# 离线演练 python Stragety/Impulse/Impulse_v204_batch.py。见V204.md。无交易、成交或联网。
# 原105股十点510300十日跌超4%优先20日高波动五股，三日涨超2.5%滞后动量五股。
# 3至90元、有量、绝对涨跌低于9.3%、20日成交额中位至少1亿元。急跌半预算，单股上限25%。
# 原样无信号对照及仅调整ETF价格的双方向演练。第41分钟首批买入上限1%分钟量，模拟至申报即止。
from copy import deepcopy
from decimal import Decimal
import pandas as pd
from archive_input_core import DAYS,archives,closing_bars,morning,seed,verify_inputs
from close_chain import ticks
from first_batch_core import first_batch
from main_data import ROOT
from pretrade_quote_core import sample

OUT = ROOT/"v204"
CASES = [(2,"base"),(3,"base"),(2,"volume"),(2,"price"),
         (2,"less"),(2,"more"),(3,"less"),(3,"more")]


def trigger(q,mode):
    new = deepcopy(q)
    factor = Decimal(".94" if mode=="dip" else "1.06")
    for values in new.values():
        values["close"][0] = float(Decimal(str(values["reference"][0]))*factor)
    return new


def fixture(day,folder,names):
    quotes = {}
    for c in names:
        raw = ticks(folder,c,day)
        quotes[c] = {j:sample(raw,day,j,c) for j in (37,38,39)}
    return quotes


def scenario(data,age,kind):
    batches = {40:{},41:{}}
    for c,rows in data.items():
        for t in batches:
            item = rows[t-age].copy()
            if kind in ("volume","price"):
                field = "close" if kind=="price" else "volume"
                item[field] = rows[t-3][field]
            elif kind in ("less","more"):
                item["volume"] = max(0,item["volume"]+(100 if kind=="more" else -100))
            batches[t][c] = item
    return batches


def run():
    verify_inputs()
    bars = seed()
    cases = pd.read_csv(ROOT/"v184/cases.csv",index_col=["day","mode"])
    assert len(cases)==10 and cases.agreed.all()
    results = []
    for day in DAYS:
        _,folder,source = archives(day)
        prior = bars[-1]["close"]
        real = morning(day,prior)
        for age in (2,3):
            assert first_batch(bars,day,real,age,dict(mode="cash",targets=[]),{})==[]
        for mode in ("dip","jump"):
            target = cases.at[(day,mode),"targets"].split()
            data = fixture(day,folder,target)
            expected = dict(mode=mode,targets=target)
            for age,kind in CASES:
                batches = scenario(data,age,kind)
                output = first_batch(bars,day,trigger(real,mode),age,expected,batches)
                assert len(output)==5
                for item in output:
                    results.append(dict(day=day,source=source,mode=mode,age=age,kind=kind,**item))
        after = closing_bars(day,prior)
        assert after["minute"]==after["five"]
        bars = bars[1:]+[after["minute"]]
    frame = pd.DataFrame(results)
    assert len(frame)==400 and not frame.duplicated(["day","mode","code","age","kind"]).any()
    return frame


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    table = run()
    OUT.mkdir(exist_ok=True,parents=True)
    table.to_csv(OUT/"batches.csv",index=False)
    print(table.groupby(["age","kind","mode"]).agg({"submitted":"sum","qty":"sum"}))
