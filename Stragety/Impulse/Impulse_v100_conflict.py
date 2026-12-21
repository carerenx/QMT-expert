# 离线检查 python Stragety/Impulse/Impulse_v100_conflict.py。依赖V99，见 V100.md。无交易入口。
# 保持V81十日跌超4%高波动五股12日，三日涨超2.5%滞后动量五股3日。价3至90元，20日成交额中位≥1亿。
# 邻分钟价格冲突时分别测试暂停买入、当日空仓次日复核、等状态一致再入、只保留共同目标。先卖后买，每侧20分钟。
from hashlib import sha256
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay

OUT = ROOT/"v100"


def scenarios(m,table):
    start = m.days.searchsorted("2021")
    dates = m.days[start:]
    raw = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
    assert dates.equals(raw.index) and len(dates)==1355
    base = {d:[m.codes.index(c) for c in row if c!="cash"] for d,row in zip(dates,raw.values)}
    yield "base",base,set()
    for minute in (29,31):
        both = table[(table.minute==minute)&(table.part=="all")]
        assert dates.equals(pd.DatetimeIndex(both.day))
        tomorrow = {}
        align = {}
        common = {}
        freeze = set()
        for x in both.itertuples():
            day = x.day
            target = base[day]
            assert [m.codes[j] for j in target]==x.base.split()
            other = [m.codes.index(c) for c in x.alternative.split()]
            assert x.changed==(target!=other)
            tomorrow[day] = [] if x.immediate or x.immediate_mode else target
            if x.changed or x.timer or x.mode_change:
                freeze.add(day)
            align[day] = [] if x.changed or x.timer or x.mode_change else target
            common[day] = [j for j in target if j in other]
        yield f"confirm{minute}",tomorrow,set()
        yield f"align{minute}",align,set()
        yield f"common{minute}",common,set()
        yield f"pause{minute}",base,freeze


def run(m,table):
    results = []
    for name,targets,freeze in scenarios(m,table):
        plan = np.full((len(m.days),5),-1,dtype=int)
        for day,indices in targets.items():
            assert len(set(indices))==len(indices)<=5
            plan[m.days.get_loc(day),:len(indices)] = indices
        if name=="base":
            baseline = plan.copy()
        for stress in (False,True):
            row,book,daily = replay(m,plan,100000,stress,5,5,freeze=freeze)
            assert not ((book.side>0)&book.date.isin(freeze)).any()
            key = f"{name}_{int(stress)}"
            folder = OUT/m.pool/key
            folder.mkdir(parents=True,exist_ok=True)
            book.to_csv(folder/"orders.csv",index=False)
            daily.to_csv(folder/"daily.csv",index=False)
            row.update(key=key,policy=name,paused=len(freeze),missing_days=int(daily.missing.gt(0).sum()),altered=int((baseline!=plan).any(axis=1).sum()),
                       removed=int((baseline>=0).sum()-(plan>=0).sum()))
            verify(m,{d:set(v) for d,v in targets.items()},SimpleNamespace(**row),OUT)
            if name=="base":
                ref = ROOT/"v92"/m.pool/f"2021_100000_{int(stress)}_5_5"
                for file in ("orders.csv","daily.csv"):
                    pd.testing.assert_frame_equal(pd.read_csv(folder/file),pd.read_csv(ref/file),check_exact=True)
            results.append(row)
    return results


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    detail = ROOT/"v99/detail.csv"
    assert sha256(detail.read_bytes().replace(b"\r\n",b"\n")).hexdigest()=="cec6ce96342288a404cec91ead36e742fe47ab74bbba588af80c73f4172d9fd7"
    data = pd.read_csv(detail,keep_default_na=False,parse_dates=["day"])
    results = []
    for label in "AEFBCD":
        results.extend(run(market(label),data[data.pool==label]))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
        print(label,len(results),flush=True)
